import os
import sqlite3
import hashlib
from pathlib import Path
from typing import Dict, List, Optional
from wechat_backup.config import find_default_decrypted_dir
from wechat_backup.models import ChatMessage, ChatSession, MessageType
from wechat_backup.msg_parser import parse_raw_message

class WeChatDBReader:
    """
    Reader for WeChat decrypted SQLite databases.
    Handles contact resolution, MD5 table mapping, ZSTD decompression, and time-range queries.
    """
    def __init__(self, base_dir: str | Path | None = None):
        self.base_dir = find_default_decrypted_dir(str(base_dir) if base_dir else None)
        self.contact_dir = self.base_dir / "contact"
        self.message_dir = self.base_dir / "message"
        self.session_dir = self.base_dir / "session"
        self._contacts_cache: Optional[Dict[str, ChatSession]] = None
        self._md5_to_user_cache: Optional[Dict[str, str]] = None

    def _get_display_name(self, username: str, remark: str | None, nick_name: str | None, alias: str | None) -> str:
        if remark and remark.strip():
            return remark.strip()
        if nick_name and nick_name.strip():
            return nick_name.strip()
        if alias and alias.strip():
            return alias.strip()
        return username

    def _is_official_account(self, username: str) -> bool:
        u_lower = username.lower()
        if u_lower.startswith("gh_") or u_lower.startswith("weixin") or "@app" in u_lower:
            return True
        system_accounts = {
            "filehelper", "fmessage", "medianote", "floatbottle",
            "notifymessage", "qqmail", "tmessage", "qmessage",
            "newsapp", "blogapp", "lbsapp", "masssendapp", "feedsapp",
            "voip", "voicevoip", "voiceinputapp", "linkedinpartner"
        }
        return u_lower in system_accounts

    def load_contacts(self) -> Dict[str, ChatSession]:
        """
        Load all contacts from contact.db.
        """
        if self._contacts_cache is not None:
            return self._contacts_cache

        contacts: Dict[str, ChatSession] = {}
        contact_db_path = self.contact_dir / "contact.db"
        if not contact_db_path.exists():
            self._contacts_cache = contacts
            return contacts

        try:
            conn = sqlite3.connect(f"file:{contact_db_path}?mode=ro", uri=True)
            conn.text_factory = lambda b: b.decode("utf-8", errors="replace") if isinstance(b, bytes) else str(b)
            cur = conn.cursor()
            tables = [t[0] for t in cur.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()]
            target_table = "contact" if "contact" in tables else ("WCContact" if "WCContact" in tables else None)
            
            if target_table:
                cols = [c[1] for c in cur.execute(f"PRAGMA table_info('{target_table}');").fetchall()]
                # Query available columns safely
                select_cols = ["username"]
                for optional_col in ["alias", "remark", "nick_name", "small_head_url", "big_head_url"]:
                    if optional_col in cols:
                        select_cols.append(optional_col)
                    else:
                        select_cols.append("'' as " + optional_col)

                query = f"SELECT {', '.join(select_cols)} FROM '{target_table}';"
                for row in cur.execute(query).fetchall():
                    uname = row[0]
                    if not uname:
                        continue
                    alias = row[1] if len(row) > 1 else ""
                    remark = row[2] if len(row) > 2 else ""
                    nickname = row[3] if len(row) > 3 else ""
                    avatar = (row[4] or row[5] or "") if len(row) > 4 else ""
                    
                    disp_name = self._get_display_name(uname, remark, nickname, alias)
                    is_chatroom = uname.endswith("@chatroom")
                    is_openim = uname.endswith("@openim")
                    is_official = self._is_official_account(uname)

                    contacts[uname] = ChatSession(
                        username=uname,
                        display_name=disp_name,
                        is_chatroom=is_chatroom,
                        is_openim=is_openim,
                        is_official=is_official,
                        avatar_url=avatar if avatar else None,
                        remark=remark or "",
                        nickname=nickname or ""
                    )
            conn.close()
        except Exception:
            pass

        self._contacts_cache = contacts
        return contacts

    def _get_message_dbs(self) -> List[Path]:
        """Find all message_*.db and biz_message_*.db files."""
        if not self.message_dir.exists():
            return []
        dbs = []
        for p in self.message_dir.glob("*.db"):
            if "fts" in p.name or "resource" in p.name or "media" in p.name or "weclaw" in p.name:
                continue
            if p.name.startswith("message_") or p.name.startswith("biz_message_"):
                dbs.append(p)
        return sorted(dbs)

    def build_md5_mapping(self) -> Dict[str, str]:
        """
        Build a dictionary mapping MD5(username) to username across all Name2Id tables.
        """
        if self._md5_to_user_cache is not None:
            return self._md5_to_user_cache

        mapping: Dict[str, str] = {}
        # Pre-seed from loaded contacts
        contacts = self.load_contacts()
        for uname in contacts.keys():
            m = hashlib.md5(uname.encode("utf-8")).hexdigest()
            mapping[m] = uname

        # Also inspect Name2Id tables in message DBs
        for db_path in self._get_message_dbs():
            try:
                conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
                conn.text_factory = lambda b: b.decode("utf-8", errors="replace") if isinstance(b, bytes) else str(b)
                cur = conn.cursor()
                tables = [t[0] for t in cur.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()]
                if "Name2Id" in tables:
                    for (uname,) in cur.execute("SELECT user_name FROM Name2Id WHERE user_name IS NOT NULL AND user_name != '';").fetchall():
                        m = hashlib.md5(uname.encode("utf-8")).hexdigest()
                        mapping[m] = uname
                conn.close()
            except Exception:
                pass

        self._md5_to_user_cache = mapping
        return mapping

    def fetch_messages_by_timerange(
        self,
        start_ts: int,
        end_ts: int,
        chat_filter: Optional[str] = None,
        exclude_official: bool = False,
        limit_per_chat: Optional[int] = None
    ) -> List[ChatSession]:
        """
        Fetch all messages across all message DBs within [start_ts, end_ts].
        """
        contacts = self.load_contacts()
        md5_to_user = self.build_md5_mapping()
        message_dbs = self._get_message_dbs()

        sessions_dict: Dict[str, ChatSession] = {}
        seen_fingerprints = set()
        filter_lower = chat_filter.strip().lower() if chat_filter else None

        for db_path in message_dbs:
            try:
                conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
                conn.text_factory = lambda b: b.decode("utf-8", errors="replace") if isinstance(b, bytes) else str(b)
                cur = conn.cursor()
                msg_tables = [t[0] for t in cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'Msg_%';").fetchall()]

                for tname in msg_tables:
                    md5_hash = tname[4:]
                    username = md5_to_user.get(md5_hash, md5_hash)
                    
                    # Resolve contact info
                    if username in contacts:
                        session = contacts[username]
                    else:
                        is_chatroom = username.endswith("@chatroom")
                        is_openim = username.endswith("@openim")
                        is_official = self._is_official_account(username)
                        session = ChatSession(
                            username=username,
                            display_name=username,
                            is_chatroom=is_chatroom,
                            is_openim=is_openim,
                            is_official=is_official
                        )
                        contacts[username] = session

                    # Apply exclude_official
                    if exclude_official and session.is_official:
                        continue

                    # Apply chat_filter
                    if filter_lower:
                        match = (
                            filter_lower in session.username.lower() or
                            filter_lower in session.display_name.lower() or
                            filter_lower in session.remark.lower() or
                            filter_lower in session.nickname.lower()
                        )
                        if not match:
                            continue

                    # Query columns in table
                    cols = [c[1] for c in cur.execute(f"PRAGMA table_info('{tname}');").fetchall()]
                    server_id_col = "server_id" if "server_id" in cols else "0 as server_id"
                    comp_col = "compress_content" if "compress_content" in cols else "NULL as compress_content"
                    msg_col = "message_content" if "message_content" in cols else "NULL as message_content"

                    query = f"""
                        SELECT local_id, {server_id_col}, local_type, create_time, status, {msg_col}, {comp_col}
                        FROM '{tname}'
                        WHERE create_time >= ? AND create_time <= ?
                        ORDER BY create_time ASC, local_id ASC
                    """
                    if limit_per_chat:
                        query += f" LIMIT {limit_per_chat}"

                    rows = cur.execute(query, (start_ts, end_ts)).fetchall()
                    if not rows:
                        continue

                    if username not in sessions_dict:
                        sessions_dict[username] = ChatSession(
                            username=session.username,
                            display_name=session.display_name,
                            is_chatroom=session.is_chatroom,
                            is_openim=session.is_openim,
                            is_official=session.is_official,
                            avatar_url=session.avatar_url,
                            remark=session.remark,
                            nickname=session.nickname,
                            messages=[]
                        )

                    current_session = sessions_dict[username]
                    for r in rows:
                        lid, sid, ltype, ctime, status, mc, cc = r
                        fprint = f"{db_path.stem}_{tname}_{lid}"
                        if fprint in seen_fingerprints:
                            continue
                        seen_fingerprints.add(fprint)

                        parsed_msg = parse_raw_message(
                            local_id=lid,
                            local_type=ltype,
                            create_time=ctime,
                            status=status,
                            raw_content=mc,
                            compress_content=cc,
                            is_chatroom=current_session.is_chatroom
                        )
                        parsed_msg.fingerprint = fprint
                        if sid:
                            parsed_msg.extra["server_id"] = sid
                        
                        # Populate sender_name if sender_id exists
                        if parsed_msg.sender_id:
                            if parsed_msg.sender_id in contacts:
                                parsed_msg.sender_name = contacts[parsed_msg.sender_id].display_name
                            else:
                                parsed_msg.sender_name = parsed_msg.sender_id

                        current_session.messages.append(parsed_msg)

                conn.close()
            except Exception:
                pass

        # Sort messages within each session and apply revoked message correlation
        from wechat_backup.msg_parser import apply_revoked_messages
        result_sessions = []
        for session in sessions_dict.values():
            if session.messages:
                session.messages.sort(key=lambda m: (m.create_time, m.local_id))
                session.messages = apply_revoked_messages(session.messages)
                result_sessions.append(session)

        result_sessions.sort(key=lambda s: s.last_message_time, reverse=True)
        return result_sessions
