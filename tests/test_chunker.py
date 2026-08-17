import pytest
from wechat_backup.models import ChatMessage, ChatSession, MessageType
from wechat_backup.chunker import chunk_chat_session, ChatChunk

def test_chunk_chat_session_time_gap():
    # Session with 2 messages in morning, 2 messages in evening (8 hours gap)
    m1 = ChatMessage(local_id=1, local_type=1, msg_type=MessageType.TEXT, create_time=1786250000, status=2, is_sent_by_me=True, display_text="早上討論太陽能項目")
    m2 = ChatMessage(local_id=2, local_type=1, msg_type=MessageType.TEXT, create_time=1786250300, status=3, is_sent_by_me=False, display_text="收到，下午出方案", sender_name="李經理")
    
    # 8 hours later (gap > 1800s)
    m3 = ChatMessage(local_id=3, local_type=1, msg_type=MessageType.TEXT, create_time=1786278800, status=3, is_sent_by_me=False, display_text="晚上大家要吃什麼？", sender_name="王工")
    m4 = ChatMessage(local_id=4, local_type=1, msg_type=MessageType.TEXT, create_time=1786278900, status=2, is_sent_by_me=True, display_text="吃火鍋吧")

    session = ChatSession(
        username="12345@chatroom",
        display_name="光伏專案討論群",
        is_chatroom=True,
        messages=[m1, m2, m3, m4]
    )

    chunks = chunk_chat_session(session, time_gap_seconds=1800)
    assert len(chunks) == 2
    # Chunk 1 has morning discussion
    assert len(chunks[0].messages) == 2
    assert "早上討論太陽能項目" in chunks[0].text
    assert "光伏專案討論群" in chunks[0].context_header
    assert "Chunk #1" in chunks[0].context_header

    # Chunk 2 has evening dinner discussion
    assert len(chunks[1].messages) == 2
    assert "晚上大家要吃什麼？" in chunks[1].text
    assert "Chunk #2" in chunks[1].context_header

def test_chunk_chat_session_max_chars_overflow():
    long_text = "重要報告內容: " + ("數據分析 " * 200) # ~1000+ chars
    messages = [
        ChatMessage(local_id=i, local_type=1, msg_type=MessageType.TEXT, create_time=1786250000 + i * 10, status=2, is_sent_by_me=True, display_text=long_text)
        for i in range(10)
    ]
    session = ChatSession(
        username="wxid_leader",
        display_name="張總",
        messages=messages
    )

    chunks = chunk_chat_session(session, time_gap_seconds=3600, max_chars_per_chunk=2000)
    assert len(chunks) >= 3
    for chunk in chunks:
        assert len(chunk.text) > 0
        assert chunk.context_header.startswith("<!-- Context:")
