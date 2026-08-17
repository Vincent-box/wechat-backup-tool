import re
import html
import xml.etree.ElementTree as ET
from typing import Any
import zstandard as zstd
from wechat_backup.models import ChatMessage, MessageType

# ZSTD decompressor instance
_ZSTD_DECOMPRESSOR = zstd.ZstdDecompressor()
_ZSTD_MAGIC = b"\x28\xb5\x2f\xfd"

# Regex for chatroom sender prefix
SENDER_PREFIX_RE = re.compile(r"^([a-zA-Z0-9_\-]+):\n", re.MULTILINE)

def clean_xml_text(text: str) -> str:
    """Unescape XML / HTML entities and strip unwanted whitespace."""
    if not text:
        return ""
    # Standard html unescape covers &lt;, &gt;, &amp;, &quot;, &#x...;
    cleaned = html.unescape(text)
    return cleaned

def decompress_content(blob: Any) -> str | None:
    """Decompress ZSTD or raw bytes to string."""
    if blob is None:
        return None
    if isinstance(blob, str):
        return blob
    if isinstance(blob, (bytes, bytearray)):
        if not blob:
            return ""
        # Check ZSTD magic header or try direct decompress
        try:
            decomp = _ZSTD_DECOMPRESSOR.decompress(bytes(blob))
            return decomp.decode("utf-8", errors="replace")
        except Exception:
            pass
        # Try direct UTF-8 decode
        try:
            return bytes(blob).decode("utf-8", errors="replace")
        except Exception:
            return f"<binary data len={len(blob)}>"
    return str(blob)

def parse_xml_safely(xml_str: str) -> ET.Element | None:
    """Parse XML string safely even with trailing junk or invalid characters."""
    if not xml_str or not isinstance(xml_str, str):
        return None
    # Locate first '<' and last '>'
    start = xml_str.find("<")
    end = xml_str.rfind(">")
    if start == -1 or end == -1 or end <= start:
        return None
    
    snippet = xml_str[start:end+1]
    # Remove null bytes or illegal control characters
    snippet = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", snippet)
    try:
        return ET.fromstring(snippet)
    except ET.ParseError:
        # Try wrapping in root if missing root
        try:
            return ET.fromstring(f"<root>{snippet}</root>")
        except Exception:
            return None

def parse_merged_forward_xml(root: ET.Element) -> tuple[str, list[ChatMessage]]:
    """Parse Type 19 merged forward message XML into a formatted summary and sub-messages."""
    sub_messages: list[ChatMessage] = []
    lines = []
    
    appmsg = root if root.tag == "appmsg" else root.find(".//appmsg")
    title = ""
    if appmsg is not None:
        title = clean_xml_text(appmsg.findtext("title") or "群聊的聊天記錄")
    
    lines.append(f"📁 [聊天記錄] {title}")
    
    for item in root.findall(".//dataitem"):
        name = clean_xml_text(item.findtext("sourcename") or "未知發言人")
        desc = clean_xml_text(item.findtext("datadesc") or "")
        dtime = clean_xml_text(item.findtext("datatime") or "")
        time_part = f"[{dtime}] " if dtime else ""
        lines.append(f"  ⤷ {time_part}{name}: {desc}")
    
    formatted_text = "\n".join(lines)
    return formatted_text, sub_messages

def parse_transfer_redpacket_xml(root: ET.Element) -> dict[str, Any]:
    """Parse Type 2000/2001 WeChat Transfer / Red Packet XML."""
    wcpay = root.find(".//wcpayinfo")
    info = {
        "feedesc": "",
        "pay_memo": "",
        "paysubtype": "",
        "status_desc": "微信轉賬",
        "receiver": ""
    }
    if wcpay is not None:
        info["feedesc"] = clean_xml_text(wcpay.findtext("feedesc") or "")
        info["pay_memo"] = clean_xml_text(wcpay.findtext("pay_memo") or "")
        subtype = wcpay.findtext("paysubtype") or ""
        info["paysubtype"] = subtype
        info["receiver"] = clean_xml_text(wcpay.findtext("receiver_username") or "")
        
        if subtype == "1":
            info["status_desc"] = "發起轉賬"
        elif subtype == "3":
            info["status_desc"] = "已收款"
        elif subtype == "4":
            info["status_desc"] = "已退還"
        else:
            info["status_desc"] = "轉賬成功"
            
    return info

def clean_quote_content(content: str) -> str:
    """Clean quoted content, parsing nested XML if present."""
    if not content:
        return ""
    if "<msg" in content or "<?xml" in content or "<appmsg" in content:
        root = parse_xml_safely(content)
        if root is not None:
            title = root.findtext(".//title")
            des = root.findtext(".//des")
            app_type = root.findtext(".//type")
            if title:
                type_prefix = ""
                if app_type == "51":
                    type_prefix = "[視頻號] "
                elif app_type in ("5", "4", "3"):
                    type_prefix = "[連結] "
                elif app_type == "6":
                    type_prefix = "[檔案] "
                return f"{type_prefix}{clean_xml_text(title)}".strip()
            if des:
                return clean_xml_text(des)
    return clean_xml_text(content)

def resolve_quote_full_text(quote_text: str, svrid: str, svrid_map: dict[str, str]) -> str:
    """Resolve full original text for a truncated quote if svrid is present in cache."""
    if svrid and svrid in svrid_map:
        full = svrid_map[svrid]
        if full and len(full) > len(quote_text.rstrip(".")):
            return full
    return quote_text

def apply_revoked_messages(messages: list[ChatMessage]) -> list[ChatMessage]:
    """Correlate revokemsg sysmsgs with original messages and mark them as revoked."""
    revoked_svrid_map = set()
    
    for msg in messages:
        if msg.msg_type in (MessageType.SYSTEM, MessageType.REVOKED) or "<sysmsg" in str(msg.raw_content):
            root = parse_xml_safely(str(msg.raw_content))
            if root is not None and root.tag == "sysmsg" and root.attrib.get("type") == "revokemsg":
                newmsgid = root.findtext(".//newmsgid") or root.findtext(".//msgid")
                if newmsgid:
                    revoked_svrid_map.add(str(newmsgid).strip())
    
    for msg in messages:
        server_id = str(msg.extra.get("server_id", ""))
        if server_id and server_id in revoked_svrid_map:
            msg.is_revoked = True
            msg.msg_type = MessageType.REVOKED
            if not msg.display_text.startswith("[已撤回]"):
                msg.display_text = f"[已撤回] {msg.display_text}"
                
    return messages

def parse_raw_message(
    local_id: int,
    local_type: int,
    create_time: int,
    status: int,
    raw_content: Any,
    compress_content: Any = None,
    is_chatroom: bool = False
) -> ChatMessage:
    """
    Parse a raw row from WCDB message table into structured ChatMessage.
    """
    is_sent_by_me = (status == 2)
    
    # 1. Resolve content string (decompress if needed)
    content_str = None
    if raw_content is not None:
        content_str = decompress_content(raw_content)
    if not content_str and compress_content is not None:
        content_str = decompress_content(compress_content)
    if content_str is None:
        content_str = ""

    # 2. Extract sender in chatroom
    sender_id = None
    body_text = content_str
    if is_chatroom and not is_sent_by_me:
        match = SENDER_PREFIX_RE.match(content_str)
        if match:
            sender_id = match.group(1)
            body_text = content_str[match.end():]

    # Default message properties
    msg_type = MessageType.TEXT
    display_text = body_text
    quote_title = None
    quote_refer = None
    url = None
    extra: dict[str, Any] = {}

    # 3. Check for Revoke or System Message
    if local_type in (10000, 10002) or "<sysmsg" in body_text:
        msg_type = MessageType.SYSTEM
        root = parse_xml_safely(body_text)
        if root is not None:
            if root.tag == "sysmsg" and root.attrib.get("type") == "revokemsg":
                msg_type = MessageType.REVOKED
                content_elem = root.find(".//content")
                if content_elem is not None and content_elem.text:
                    display_text = clean_xml_text(content_elem.text)
                else:
                    display_text = "[撤回了一條訊息]"
            else:
                # Generic system msg
                content_elem = root.find(".//content") or root.find(".//template")
                if content_elem is not None and content_elem.text:
                    display_text = clean_xml_text(content_elem.text)
                else:
                    display_text = clean_xml_text(body_text)
        return ChatMessage(
            local_id=local_id,
            local_type=local_type,
            msg_type=msg_type,
            create_time=create_time,
            status=status,
            is_sent_by_me=is_sent_by_me,
            display_text=display_text,
            sender_id=sender_id,
            raw_content=content_str,
            extra=extra
        )

    # 4. Check for Image
    if local_type == 3 or ("<msg" in body_text and "<img" in body_text):
        msg_type = MessageType.IMAGE
        display_text = "[圖片]"
        root = parse_xml_safely(body_text)
        if root is not None:
            img_elem = root if root.tag == "img" else root.find(".//img")
            if img_elem is not None:
                extra["md5"] = img_elem.attrib.get("md5", "")
                extra["aeskey"] = img_elem.attrib.get("aeskey", "")
                extra["length"] = img_elem.attrib.get("length", "0")
        return ChatMessage(
            local_id=local_id,
            local_type=local_type,
            msg_type=msg_type,
            create_time=create_time,
            status=status,
            is_sent_by_me=is_sent_by_me,
            display_text=display_text,
            sender_id=sender_id,
            raw_content=content_str,
            extra=extra
        )

    # 5. Check for Voice
    if local_type == 34:
        msg_type = MessageType.VOICE
        display_text = "[語音訊息]"
        return ChatMessage(
            local_id=local_id,
            local_type=local_type,
            msg_type=msg_type,
            create_time=create_time,
            status=status,
            is_sent_by_me=is_sent_by_me,
            display_text=display_text,
            sender_id=sender_id,
            raw_content=content_str,
            extra=extra
        )

    # 6. Check for Video
    if local_type == 43 or ("<msg" in body_text and "<videomsg" in body_text):
        msg_type = MessageType.VIDEO
        display_text = "[影片]"
        root = parse_xml_safely(body_text)
        if root is not None:
            v_elem = root if root.tag == "videomsg" else root.find(".//videomsg")
            if v_elem is not None:
                playlength = v_elem.attrib.get("playlength", "0")
                display_text = f"[影片 {playlength}秒]"
                extra["playlength"] = playlength
        return ChatMessage(
            local_id=local_id,
            local_type=local_type,
            msg_type=msg_type,
            create_time=create_time,
            status=status,
            is_sent_by_me=is_sent_by_me,
            display_text=display_text,
            sender_id=sender_id,
            raw_content=content_str,
            extra=extra
        )

    # 7. Check for Emoji / Sticker
    if local_type == 47 or ("<msg" in body_text and "<emoji" in body_text):
        msg_type = MessageType.EMOJI
        display_text = "[動畫表情]"
        root = parse_xml_safely(body_text)
        if root is not None:
            e_elem = root if root.tag == "emoji" else root.find(".//emoji")
            if e_elem is not None:
                extra["md5"] = e_elem.attrib.get("md5", "")
        return ChatMessage(
            local_id=local_id,
            local_type=local_type,
            msg_type=msg_type,
            create_time=create_time,
            status=status,
            is_sent_by_me=is_sent_by_me,
            display_text=display_text,
            sender_id=sender_id,
            raw_content=content_str,
            extra=extra
        )

    # 8. Check for Location
    if local_type == 48 or ("<msg" in body_text and "<location" in body_text):
        msg_type = MessageType.LOCATION
        display_text = "[位置資訊]"
        root = parse_xml_safely(body_text)
        if root is not None:
            loc_elem = root if root.tag == "location" else root.find(".//location")
            if loc_elem is not None:
                label = loc_elem.attrib.get("label", "")
                poiname = loc_elem.attrib.get("poiname", "")
                display_text = f"[位置] {poiname or label or '位置資訊'}"
        return ChatMessage(
            local_id=local_id,
            local_type=local_type,
            msg_type=msg_type,
            create_time=create_time,
            status=status,
            is_sent_by_me=is_sent_by_me,
            display_text=display_text,
            sender_id=sender_id,
            raw_content=content_str,
            extra=extra
        )

    # 9. Check for AppMsg (Links, Files, Quotes, Miniprograms, Channels, etc.)
    if "<appmsg" in body_text or "<msg" in body_text:
        root = parse_xml_safely(body_text)
        if root is not None:
            appmsg = root.find(".//appmsg")
            if appmsg is not None:
                app_type = appmsg.findtext("type") or "0"
                title_raw = appmsg.findtext("title") or ""
                title = clean_xml_text(title_raw)
                des_raw = appmsg.findtext("des") or ""
                des = clean_xml_text(des_raw)
                url_raw = appmsg.findtext("url") or ""
                url = clean_xml_text(url_raw)

                # Type 57: Quote Reply
                if app_type == "57":
                    msg_type = MessageType.QUOTE
                    quote_title = title
                    refer = appmsg.find(".//refermsg")
                    if refer is not None:
                        quote_refer = {
                            "type": refer.findtext("type") or "1",
                            "fromusr": refer.findtext("fromusr") or "",
                            "displayname": clean_xml_text(refer.findtext("displayname") or ""),
                            "content": clean_quote_content(refer.findtext("content") or ""),
                        }
                    ref_who = (quote_refer.get("displayname") or quote_refer.get("fromusr")) if quote_refer else ""
                    ref_text = quote_refer.get("content") if quote_refer else ""
                    if ref_who or ref_text:
                        display_text = f"{title}\n⤷ 引用 {ref_who}: {ref_text}".strip()
                    else:
                        display_text = title

                # Type 6: File attachment
                elif app_type == "6":
                    msg_type = MessageType.FILE
                    display_text = f"[檔案] {title}" if title else "[檔案]"

                # Type 5, 4: Web URL / Article
                elif app_type in ("5", "4", "3"):
                    msg_type = MessageType.LINK
                    display_text = f"[連結] {title}" if title else "[連結]"

                # Type 19: Merged Chat History
                elif app_type == "19":
                    msg_type = MessageType.TEXT
                    formatted, subs = parse_merged_forward_xml(root)
                    display_text = formatted
                    sub_messages = subs

                # Type 33, 36: Mini Program
                elif app_type in ("33", "36"):
                    msg_type = MessageType.MINIPROGRAM
                    display_text = f"[小程式] {title}" if title else "[小程式]"

                # Type 51 / Channels Video
                elif app_type == "51" or appmsg.find(".//finderFeed") is not None:
                    msg_type = MessageType.CHANNELS
                    display_text = f"[視頻號] {title}" if title else "[視頻號]"

                # Type 2000 / 2001: Red Packet / Transfer
                elif app_type in ("2000", "2001"):
                    msg_type = MessageType.SYSTEM
                    t_info = parse_transfer_redpacket_xml(root)
                    extra.update(t_info)
                    feedesc = t_info.get("feedesc", "")
                    pay_memo = t_info.get("pay_memo", "")
                    s_desc = t_info.get("status_desc", "微信轉賬")
                    
                    parts = [f"[{s_desc}]"]
                    if feedesc:
                        parts.append(feedesc)
                    if pay_memo:
                        parts.append(f"(備註: {pay_memo})")
                    if not feedesc and not pay_memo:
                        parts.append(title or "微信轉賬/紅包")
                    display_text = " ".join(parts)

                else:
                    if title:
                        display_text = title
                    elif des:
                        display_text = des

                return ChatMessage(
                    local_id=local_id,
                    local_type=local_type,
                    msg_type=msg_type,
                    create_time=create_time,
                    status=status,
                    is_sent_by_me=is_sent_by_me,
                    display_text=display_text,
                    sender_id=sender_id,
                    quote_title=quote_title,
                    quote_refer=quote_refer,
                    url=url,
                    raw_content=content_str,
                    extra=extra
                )

    # 10. Default Plain Text
    return ChatMessage(
        local_id=local_id,
        local_type=local_type,
        msg_type=MessageType.TEXT,
        create_time=create_time,
        status=status,
        is_sent_by_me=is_sent_by_me,
        display_text=display_text,
        sender_id=sender_id,
        raw_content=content_str,
        extra=extra
    )
