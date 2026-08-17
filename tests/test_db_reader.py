import os
import sqlite3
import hashlib
import tempfile
import pytest
from wechat_backup.db_reader import WeChatDBReader
from wechat_backup.models import MessageType

@pytest.fixture
def mock_wechat_env(tmp_path):
    """Creates a temporary mock WeChat decrypted database structure."""
    decrypted_dir = tmp_path / "decrypted"
    contact_dir = decrypted_dir / "contact"
    message_dir = decrypted_dir / "message"
    session_dir = decrypted_dir / "session"
    
    contact_dir.mkdir(parents=True)
    message_dir.mkdir(parents=True)
    session_dir.mkdir(parents=True)
    
    # 1. Setup contact.db
    contact_db_path = contact_dir / "contact.db"
    conn = sqlite3.connect(contact_db_path)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE contact (
            id INTEGER PRIMARY KEY,
            username TEXT,
            alias TEXT,
            remark TEXT,
            nick_name TEXT,
            small_head_url TEXT,
            big_head_url TEXT
        );
    """)
    cur.execute("INSERT INTO contact VALUES (1, 'wxid_alice', 'alice_alias', '愛麗絲(好友)', 'Alice', 'https://avatar/alice.jpg', '');")
    cur.execute("INSERT INTO contact VALUES (2, 'wxid_bob', 'bob_alias', '', 'Bob', '', '');")
    cur.execute("INSERT INTO contact VALUES (3, 'group123@chatroom', '', '', '研發團隊群組', '', '');")
    conn.commit()
    conn.close()
    
    # 2. Setup message_0.db
    msg_db_path = message_dir / "message_0.db"
    conn = sqlite3.connect(msg_db_path)
    cur = conn.cursor()
    cur.execute("CREATE TABLE Name2Id (user_name TEXT, is_session INTEGER);")
    cur.execute("INSERT INTO Name2Id VALUES ('wxid_alice', 0);")
    cur.execute("INSERT INTO Name2Id VALUES ('group123@chatroom', 1);")
    
    # Create Msg table for wxid_alice
    alice_md5 = hashlib.md5("wxid_alice".encode("utf-8")).hexdigest()
    cur.execute(f"""
        CREATE TABLE Msg_{alice_md5} (
            local_id INTEGER PRIMARY KEY,
            server_id INTEGER,
            local_type INTEGER,
            create_time INTEGER,
            status INTEGER,
            message_content TEXT,
            compress_content BLOB
        );
    """)
    # Alice messages (Timestamps on 2026-08-16)
    cur.execute(f"INSERT INTO Msg_{alice_md5} VALUES (1, 101, 1, 1786840000, 3, '你好，專案進度如何？', NULL);")
    cur.execute(f"INSERT INTO Msg_{alice_md5} VALUES (2, 102, 1, 1786843600, 2, '已經在進行備份模組實作。', NULL);")
    # Alice message outside range (e.g. 2026-08-01)
    cur.execute(f"INSERT INTO Msg_{alice_md5} VALUES (3, 103, 1, 1785500000, 3, '舊訊息', NULL);")
    
    # Create Msg table for group123@chatroom
    group_md5 = hashlib.md5("group123@chatroom".encode("utf-8")).hexdigest()
    cur.execute(f"""
        CREATE TABLE Msg_{group_md5} (
            local_id INTEGER PRIMARY KEY,
            server_id INTEGER,
            local_type INTEGER,
            create_time INTEGER,
            status INTEGER,
            message_content TEXT,
            compress_content BLOB
        );
    """)
    cur.execute(f"INSERT INTO Msg_{group_md5} VALUES (1, 201, 1, 1786850000, 3, 'wxid_bob:\n大家辛苦了！', NULL);")
    
    conn.commit()
    conn.close()
    
    return decrypted_dir

def test_reader_load_contacts(mock_wechat_env):
    reader = WeChatDBReader(base_dir=str(mock_wechat_env))
    contacts = reader.load_contacts()
    
    assert "wxid_alice" in contacts
    assert contacts["wxid_alice"].display_name == "愛麗絲(好友)"
    assert contacts["wxid_alice"].avatar_url == "https://avatar/alice.jpg"
    assert "group123@chatroom" in contacts
    assert contacts["group123@chatroom"].is_chatroom is True

def test_reader_fetch_messages_in_range(mock_wechat_env):
    reader = WeChatDBReader(base_dir=str(mock_wechat_env))
    # Time range covering 2026-08-16
    start_ts = 1786800000
    end_ts = 1786890000
    
    sessions = reader.fetch_messages_by_timerange(start_ts=start_ts, end_ts=end_ts)
    
    assert len(sessions) == 2
    session_map = {s.username: s for s in sessions}
    
    alice_session = session_map["wxid_alice"]
    assert alice_session.display_name == "愛麗絲(好友)"
    assert len(alice_session.messages) == 2
    assert alice_session.messages[0].display_text == "你好，專案進度如何？"
    assert alice_session.messages[1].is_sent_by_me is True
    
    group_session = session_map["group123@chatroom"]
    assert len(group_session.messages) == 1
    assert group_session.messages[0].sender_id == "wxid_bob"
    assert group_session.messages[0].sender_name == "Bob"
    assert group_session.messages[0].display_text == "大家辛苦了！"

def test_reader_filter_specific_chat(mock_wechat_env):
    reader = WeChatDBReader(base_dir=str(mock_wechat_env))
    start_ts = 1786800000
    end_ts = 1786890000
    
    sessions = reader.fetch_messages_by_timerange(
        start_ts=start_ts,
        end_ts=end_ts,
        chat_filter="愛麗絲"
    )
    assert len(sessions) == 1
    assert sessions[0].username == "wxid_alice"
