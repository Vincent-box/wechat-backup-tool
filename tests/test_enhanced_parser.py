import pytest
from wechat_backup.models import ChatMessage, MessageType
from wechat_backup.msg_parser import (
    parse_raw_message,
    parse_merged_forward_xml,
    parse_transfer_redpacket_xml,
    apply_revoked_messages
)

def test_parse_transfer_redpacket_xml():
    xml = """<?xml version="1.0"?>
    <msg>
        <appmsg appid="" sdkver="0">
            <title><![CDATA[微信转账]]></title>
            <type>2000</type>
            <wcpayinfo>
                <paysubtype>3</paysubtype>
                <feedesc><![CDATA[¥50000.00]]></feedesc>
                <pay_memo><![CDATA[第一期太陽能設備款]]></pay_memo>
                <receiver_username><![CDATA[wxid_receiver]]></receiver_username>
            </wcpayinfo>
        </appmsg>
    </msg>"""
    parsed = parse_raw_message(
        local_id=10,
        local_type=49,
        create_time=1786252676,
        status=2,
        raw_content=xml,
        is_chatroom=False
    )
    assert parsed.msg_type == MessageType.SYSTEM or parsed.msg_type == MessageType.TEXT
    assert "¥50000.00" in parsed.display_text
    assert "第一期太陽能設備款" in parsed.display_text
    assert parsed.extra.get("feedesc") == "¥50000.00"
    assert parsed.extra.get("pay_memo") == "第一期太陽能設備款"
    assert parsed.extra.get("status_desc") in ("已收款", "轉賬成功", "微信轉賬")

def test_parse_merged_forward_xml():
    xml = """<?xml version="1.0"?>
    <msg>
        <appmsg appid="" sdkver="0">
            <title><![CDATA[群聊的聊天记录]]></title>
            <des><![CDATA[張總: 方案A可行嗎\n李經理: 成本偏高\n王工: 建議採用方案B]]></des>
            <type>19</type>
            <recordinfo>
                <datalist>
                    <dataitem datatype="1">
                        <sourcename><![CDATA[張總]]></sourcename>
                        <datadesc><![CDATA[方案A可行嗎？]]></datadesc>
                        <datatime><![CDATA[2026-08-16 10:00:00]]></datatime>
                    </dataitem>
                    <dataitem datatype="1">
                        <sourcename><![CDATA[李經理]]></sourcename>
                        <datadesc><![CDATA[成本偏高，需重新評估。]]></datadesc>
                        <datatime><![CDATA[2026-08-16 10:05:00]]></datatime>
                    </dataitem>
                </datalist>
            </recordinfo>
        </appmsg>
    </msg>"""
    parsed = parse_raw_message(
        local_id=11,
        local_type=49,
        create_time=1786252676,
        status=3,
        raw_content=xml,
        is_chatroom=True
    )
    assert parsed.msg_type == MessageType.TEXT
    assert "群聊的聊天記錄" in parsed.display_text or "群聊的聊天记录" in parsed.display_text
    assert "張總" in parsed.display_text
    assert "方案A可行嗎？" in parsed.display_text
    assert "李經理" in parsed.display_text

def test_apply_revoked_messages():
    # Message 1 sent by user
    msg1 = ChatMessage(
        local_id=101,
        local_type=1,
        msg_type=MessageType.TEXT,
        create_time=1786252600,
        status=2,
        is_sent_by_me=True,
        display_text="這是一條打錯字的發言",
        extra={"server_id": 999001}
    )
    # Message 2 is sysmsg revoking msg1
    revoke_xml = '<sysmsg type="revokemsg"><revokemsg><session>wxid_test</session><newmsgid>999001</newmsgid><content>"我" 撤回了一條訊息</content></revokemsg></sysmsg>'
    msg2 = parse_raw_message(
        local_id=102,
        local_type=10000,
        create_time=1786252610,
        status=4,
        raw_content=revoke_xml,
        is_chatroom=False
    )
    
    messages = [msg1, msg2]
    processed = apply_revoked_messages(messages)
    # msg1 should now be marked as revoked or its text updated/tombstoned
    revoked_msg1 = next(m for m in processed if m.local_id == 101)
    assert revoked_msg1.is_revoked is True or revoked_msg1.msg_type == MessageType.REVOKED

def test_quote_full_text_resolution():
    from wechat_backup.msg_parser import resolve_quote_full_text
    truncated_quote = "這是一個非常長的文章..."
    full_text_db = {"987654321": "這是一個非常長的文章，完整內容包括了所有細節與關鍵論點，不應該被截斷。"}
    
    resolved = resolve_quote_full_text(
        quote_text=truncated_quote,
        svrid="987654321",
        svrid_map=full_text_db
    )
    assert resolved == "這是一個非常長的文章，完整內容包括了所有細節與關鍵論點，不應該被截斷。"

def test_clean_quote_content_with_nested_xml():
    from wechat_backup.msg_parser import clean_quote_content
    nested_xml = '<?xml version="1.0"?><msg><appmsg><title>四部委聯合發布綠電新政</title><type>5</type></appmsg></msg>'
    cleaned = clean_quote_content(nested_xml)
    assert "四部委聯合發布綠電新政" in cleaned
    assert "<?xml" not in cleaned
