import os
from pathlib import Path
from typing import List, Optional
from datetime import datetime
from wechat_backup.models import ChatMessage, ChatSession, MessageType
from wechat_backup.exporters.sanitizer import (
    sanitize_filename,
    escape_markdown_text,
    escape_obsidian_tags,
    format_yaml_frontmatter,
    collapse_chat_noise,
    mask_pii
)
from wechat_backup.chunker import format_message_line

class MarkdownExporter:
    """
    Markdown and Obsidian-compatible exporter for WeChat chat histories.
    Supports single-session files, daily rollups, RAG chunk formatting,
    noise reduction, PII masking, and safe filename/tag sanitization.
    """
    def __init__(
        self,
        output_dir: str | Path = "./knowledge",
        mask_pii_enabled: bool = False,
        filter_noise: bool = False,
        media_relative_dir: str = "attachments"
    ):
        self.output_dir = Path(output_dir).expanduser().resolve()
        self.mask_pii_enabled = mask_pii_enabled
        self.filter_noise = filter_noise
        self.media_relative_dir = media_relative_dir

    def _clean_text(self, text: str) -> str:
        """Apply Markdown escaping, Obsidian tag escaping, and optional PII masking."""
        if not text:
            return ""
        processed = escape_markdown_text(text)
        processed = escape_obsidian_tags(processed)
        if self.mask_pii_enabled:
            processed = mask_pii(processed)
        return processed

    def format_message(self, msg: ChatMessage, is_chatroom: bool) -> str:
        """Format a single ChatMessage into Obsidian-friendly Markdown."""
        time_str = msg.datetime_str or str(msg.create_time)
        sender_label = "我" if msg.is_sent_by_me else (msg.sender_name or msg.sender_id or "對方")
        
        display_text = self._clean_text(msg.display_text)
        
        # Handle Quotes
        if msg.quote_title or msg.quote_refer:
            ref_who = ""
            ref_text = ""
            if msg.quote_refer:
                ref_who = self._clean_text(msg.quote_refer.get("displayname") or msg.quote_refer.get("fromusr") or "")
                ref_text = self._clean_text(msg.quote_refer.get("content") or "")
            
            title_text = self._clean_text(msg.quote_title) if msg.quote_title else display_text
            quote_block = f"\n> 💬 引用 @{ref_who}: {ref_text}\n" if (ref_who or ref_text) else ""
            return f"- `[{time_str}]` **{sender_label}**: {title_text}{quote_block}".strip()

        # Handle OCR text if present
        if msg.ocr_text:
            ocr_clean = self._clean_text(msg.ocr_text)
            display_text += f"\n  > 🔍 *[OCR 文本]*: {ocr_clean}"

        return f"- `[{time_str}]` **{sender_label}**: {display_text}"

    def export_sessions(self, sessions: List[ChatSession], date_desc: str = "") -> List[Path]:
        """
        Export each chat session to an individual Markdown file under output_dir/chats/.
        """
        chats_dir = self.output_dir / "chats"
        chats_dir.mkdir(parents=True, exist_ok=True)

        exported_paths: List[Path] = []

        for session in sessions:
            if not session.messages:
                continue

            safe_name = sanitize_filename(session.display_name)
            file_path = chats_dir / f"{safe_name}.md"

            # Prepare Frontmatter
            tag_type = "wechat/group" if session.is_chatroom else "wechat/direct"
            if session.is_official:
                tag_type = "wechat/official"
            elif session.is_openim:
                tag_type = "wechat/openim"

            metadata = {
                "title": session.display_name,
                "username": session.username,
                "is_chatroom": session.is_chatroom,
                "date_range": date_desc or datetime.now().strftime("%Y-%m-%d"),
                "message_count": len(session.messages),
                "tags": ["wechat/chat", tag_type]
            }

            frontmatter = format_yaml_frontmatter(metadata)

            # Format body
            lines = [frontmatter]
            lines.append(f"# 💬 {self._clean_text(session.display_name)}\n")
            
            msgs_to_format = session.messages
            if self.filter_noise:
                # Pre-collapse noise
                dict_msgs = [{"sender": m.sender_name or ("我" if m.is_sent_by_me else "對方"), "text": m.display_text, "_raw": m} for m in session.messages]
                collapsed = collapse_chat_noise(dict_msgs)
                for item in collapsed:
                    if item.get("is_summary"):
                        lines.append(f"\n> ℹ️ *{item['text']}*\n")
                    else:
                        raw_msg = item["_raw"]
                        lines.append(self.format_message(raw_msg, session.is_chatroom))
            else:
                for m in msgs_to_format:
                    lines.append(self.format_message(m, session.is_chatroom))

            full_content = "\n".join(lines) + "\n"
            file_path.write_text(full_content, encoding="utf-8")
            exported_paths.append(file_path)

        return exported_paths

    def export_daily_rollup(self, sessions: List[ChatSession], date_str: str) -> Path:
        """
        Export all active chat sessions into a single consolidated daily rollup note.
        """
        daily_dir = self.output_dir / "daily"
        daily_dir.mkdir(parents=True, exist_ok=True)

        safe_date = sanitize_filename(date_str)
        file_path = daily_dir / f"{safe_date}.md"

        metadata = {
            "title": f"微信對話彙整 ({date_str})",
            "date": date_str,
            "total_sessions": len(sessions),
            "total_messages": sum(len(s.messages) for s in sessions),
            "tags": ["wechat/daily_rollup"]
        }

        lines = [format_yaml_frontmatter(metadata)]
        lines.append(f"# 📅 微信對話彙整 ({date_str})\n")

        # Table of Contents
        lines.append("### 📋 今日會話清單\n")
        lines.append("| 會話名稱 | 類型 | 訊息數 |")
        lines.append("| :--- | :--- | :--- |")
        for s in sessions:
            stype = "群聊" if s.is_chatroom else ("企微" if s.is_openim else "個人")
            safe_sname = self._clean_text(s.display_name)
            lines.append(f"| {safe_sname} | {stype} | {len(s.messages)} |")
        lines.append("\n---\n")

        # Session sections
        for s in sessions:
            icon = "👥" if s.is_chatroom else "💬"
            safe_title = sanitize_filename(s.display_name)
            lines.append(f"## {icon} {safe_title}\n")
            for m in s.messages:
                lines.append(self.format_message(m, s.is_chatroom))
            lines.append("\n---\n")

        full_content = "\n".join(lines) + "\n"
        file_path.write_text(full_content, encoding="utf-8")
        return file_path
