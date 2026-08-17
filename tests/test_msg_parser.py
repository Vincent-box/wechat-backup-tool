import pytest
import zstandard as zstd
from wechat_backup.models import ChatMessage, MessageType
from wechat_backup.msg_parser import parse_raw_message, clean_xml_text

def test_clean_xml_text():
    raw = "Hello &lt;World&gt; &amp; &#x20;test"
    cleaned = clean_xml_text(raw)
    assert cleaned == "Hello <World> &  test"

def test_parse_plain_text():
    parsed = parse_raw_message(
        local_id=1,
        local_type=1,
        create_time=1786252676,
        status=2,
        raw_content="今天天氣真好！",
        compress_content=None,
        is_chatroom=False
    )
    assert parsed.msg_type == MessageType.TEXT
    assert parsed.display_text == "今天天氣真好！"
    assert parsed.is_sent_by_me is True
    assert parsed.sender_id is None

def test_parse_zstd_compressed_text():
    dctx = zstd.ZstdCompressor()
    compressed = dctx.compress("這是一段壓縮訊息".encode("utf-8"))
    parsed = parse_raw_message(
        local_id=2,
        local_type=1,
        create_time=1786252676,
        status=3,
        raw_content=compressed,
        compress_content=None,
        is_chatroom=False
    )
    assert parsed.msg_type == MessageType.TEXT
    assert parsed.display_text == "這是一段壓縮訊息"
    assert parsed.is_sent_by_me is False

def test_parse_chatroom_sender_prefix():
    raw = "wxid_sender123:\n各位好，今天開會時間改到下午兩點。"
    parsed = parse_raw_message(
        local_id=3,
        local_type=1,
        create_time=1786252676,
        status=3,
        raw_content=raw,
        compress_content=None,
        is_chatroom=True
    )
    assert parsed.sender_id == "wxid_sender123"
    assert parsed.display_text == "各位好，今天開會時間改到下午兩點。"

def test_parse_quote_reply():
    xml = """wxid_user1:\n<?xml version="1.0"?>
<msg>
    <appmsg appid="" sdkver="0">
        <title>收到，我會準時出席</title>
        <type>57</type>
        <refermsg>
            <type>1</type>
            <svrid>123456</svrid>
            <fromusr>wxid_leader</fromusr>
            <displayname>張總</displayname>
            <content>今天下午兩點開會</content>
        </refermsg>
    </appmsg>
</msg>"""
    parsed = parse_raw_message(
        local_id=4,
        local_type=244813135921,
        create_time=1786252676,
        status=3,
        raw_content=xml,
        compress_content=None,
        is_chatroom=True
    )
    assert parsed.msg_type == MessageType.QUOTE
    assert parsed.sender_id == "wxid_user1"
    assert "收到，我會準時出席" in parsed.display_text
    assert parsed.quote_title == "收到，我會準時出席"
    assert parsed.quote_refer is not None
    assert "張總" in parsed.quote_refer.get("displayname", "") or "今天下午兩點開會" in parsed.quote_refer.get("content", "")

def test_parse_file_attachment():
    xml = """<?xml version="1.0"?>
<msg>
    <appmsg appid="" sdkver="0">
        <title>2026年度綠能財務報表.pdf</title>
        <des>10.5 MB</des>
        <type>6</type>
        <appattach>
            <totallen>11010048</totallen>
        </appattach>
    </appmsg>
</msg>"""
    parsed = parse_raw_message(
        local_id=5,
        local_type=25769803825,
        create_time=1786252676,
        status=2,
        raw_content=xml,
        compress_content=None,
        is_chatroom=False
    )
    assert parsed.msg_type == MessageType.FILE
    assert "2026年度綠能財務報表.pdf" in parsed.display_text

def test_parse_link_article():
    xml = """<?xml version="1.0"?>
<msg>
    <appmsg appid="" sdkver="0">
        <title>四部委聯合發布綠電直連新政</title>
        <des>國家發改委最新通知詳解</des>
        <url>https://example.com/news/123</url>
        <type>5</type>
    </appmsg>
</msg>"""
    parsed = parse_raw_message(
        local_id=6,
        local_type=49,
        create_time=1786252676,
        status=3,
        raw_content=xml,
        compress_content=None,
        is_chatroom=False
    )
    assert parsed.msg_type == MessageType.LINK
    assert "四部委聯合發布綠電直連新政" in parsed.display_text
    assert parsed.url == "https://example.com/news/123"

def test_parse_image_xml():
    xml = """wxid_user2:\n<msg><img length="12345" aeskey="abcdef" md5="1234567890abcdef" /></msg>"""
    parsed = parse_raw_message(
        local_id=7,
        local_type=3,
        create_time=1786252676,
        status=3,
        raw_content=xml,
        compress_content=None,
        is_chatroom=True
    )
    assert parsed.msg_type == MessageType.IMAGE
    assert parsed.sender_id == "wxid_user2"
    assert parsed.display_text == "[圖片]"

def test_parse_emoji_xml():
    xml = """<msg><emoji md5="abc123emoji" type="2" /></msg>"""
    parsed = parse_raw_message(
        local_id=8,
        local_type=47,
        create_time=1786252676,
        status=2,
        raw_content=xml,
        compress_content=None,
        is_chatroom=False
    )
    assert parsed.msg_type == MessageType.EMOJI
    assert parsed.display_text == "[動畫表情]"

def test_parse_revoke_sysmsg():
    xml = """<sysmsg type="revokemsg"><revokemsg><content>"李經理" 撤回了一條訊息</content></revokemsg></sysmsg>"""
    parsed = parse_raw_message(
        local_id=9,
        local_type=10000,
        create_time=1786252676,
        status=4,
        raw_content=xml,
        compress_content=None,
        is_chatroom=False
    )
    assert parsed.msg_type == MessageType.REVOKED
    assert "撤回了一條訊息" in parsed.display_text
