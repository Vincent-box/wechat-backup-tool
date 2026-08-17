import re
import html
import hashlib
from typing import Any, Dict, List

# Regex for illegal filename characters on macOS/Windows/Linux
ILLEGAL_FILENAME_CHARS = re.compile(r'[/\\:*?"<>|\x00-\x1f\x7f]')

# Regex for HTML tags to escape
HTML_TAG_RE = re.compile(r'<(script|style|iframe|object|embed|form)[^>]*>.*?</\1>', re.IGNORECASE | re.DOTALL)
ANY_HTML_TAG = re.compile(r'<(/?[a-zA-Z][a-zA-Z0-9]*(\s+[^>]*)?)>')

# Regex for Obsidian #tag pattern (word starting with # preceded by space/start of line)
OBSIDIAN_TAG_RE = re.compile(r'(?<!\S)#([a-zA-Z0-9_\u4e00-\u9fa5]+)')

# Common chit-chat acknowledgment patterns
NOISE_PATTERNS = {
    "收到", "+1", "1", "好的", "ok", "OK", "Ok", "[OK]", "👌", "👍", "已收到", "謝謝", "谢谢",
    "[動畫表情]", "[表情]", "同上", "同意", "贊同", "赞同"
}

# PII Regex patterns
PHONE_CN_RE = re.compile(r'(?<!\d)(1[3-9]\d)(\d{4})(\d{4})(?!\d)')
ID_CARD_CN_RE = re.compile(r'(?<!\d)([1-9]\d{5})\d{8}(\d{3}[\dXx])(?!\d)')
API_KEY_RE = re.compile(r'(sk-[a-zA-Z0-9_\-]{20,}|ghp_[a-zA-Z0-9]{30,}|AIzaSy[a-zA-Z0-9_\-]{33})')


def sanitize_filename(name: str, max_len: int = 64) -> str:
    """
    Sanitize chatroom or user names to create safe filenames across macOS, Windows, and Linux.
    Truncates names exceeding max_len and appends an 8-character MD5 hash for uniqueness.
    """
    if not name or not name.strip():
        return "unnamed_chat"

    cleaned = ILLEGAL_FILENAME_CHARS.sub("_", name.strip())
    # Remove leading/trailing periods or spaces
    cleaned = cleaned.strip(". ")
    if not cleaned:
        cleaned = "unnamed_chat"

    if len(cleaned) > max_len:
        h = hashlib.md5(name.encode("utf-8")).hexdigest()[:8]
        prefix_len = max_len - 9
        cleaned = f"{cleaned[:prefix_len]}_{h}"

    return cleaned


def escape_markdown_text(text: str) -> str:
    """
    Safely escape Markdown syntax (like tables pipes, raw script tags, and nested triple backticks).
    """
    if not text:
        return ""

    # Escape HTML script/style tags
    safe = html.escape(text, quote=False)

    # Escape pipe characters to avoid breaking markdown tables
    safe = safe.replace("|", "\\|")

    # Escape triple backticks inside messages to prevent code fence breaks
    safe = safe.replace("```", "\\`\\`\\`")

    return safe


def escape_obsidian_tags(text: str) -> str:
    """
    Escape hashtag syntax in text so Obsidian does not index them as global tags.
    Example: '#123' -> '\\#123', '#TODO' -> '\\#TODO'
    """
    if not text:
        return ""
    return OBSIDIAN_TAG_RE.sub(r'\\#\1', text)


def format_yaml_frontmatter(metadata: Dict[str, Any]) -> str:
    """
    Generate valid and robust YAML frontmatter string for Obsidian and Markdown notes.
    Quotes strings containing special characters.
    """
    lines = ["---"]
    for key, val in metadata.items():
        if isinstance(val, str):
            # Escape inner double quotes
            escaped_val = val.replace('\\', '\\\\').replace('"', '\\"')
            lines.append(f'{key}: "{escaped_val}"')
        elif isinstance(val, bool):
            lines.append(f"{key}: {'true' if val else 'false'}")
        elif isinstance(val, (int, float)):
            lines.append(f"{key}: {val}")
        elif isinstance(val, list):
            lines.append(f"{key}:")
            for item in val:
                if isinstance(item, str):
                    escaped_item = item.replace('\\', '\\\\').replace('"', '\\"')
                    lines.append(f'  - "{escaped_item}"')
                else:
                    lines.append(f"  - {item}")
        elif isinstance(val, dict):
            lines.append(f"{key}:")
            for sub_k, sub_v in val.items():
                lines.append(f'  {sub_k}: "{sub_v}"')
        elif val is None:
            lines.append(f"{key}: null")
        else:
            lines.append(f'{key}: "{str(val)}"')
    lines.append("---\n")
    return "\n".join(lines)


def is_noise_message(text: str) -> bool:
    """Check if message is a simple acknowledgment / sticker / noise."""
    if not text:
        return True
    cleaned = text.strip()
    return cleaned in NOISE_PATTERNS or len(cleaned) <= 2 and cleaned in {"1", "好", "对", "恩", "嗯", "ok", "OK"}


def collapse_chat_noise(messages: List[Dict[str, Any]], min_streak: int = 3) -> List[Dict[str, Any]]:
    """
    Collapse consecutive acknowledgment noise messages (e.g. 5 '收到' in a row)
    into a single summary entry to improve RAG information density.
    """
    if not messages:
        return []

    result = []
    noise_buffer = []

    for msg in messages:
        text = msg.get("text", "")
        if is_noise_message(text):
            noise_buffer.append(msg)
        else:
            if len(noise_buffer) >= min_streak:
                count = len(noise_buffer)
                sample_noise = noise_buffer[0].get("text", "收到")
                summary_msg = {
                    "sender": "系統/彙整",
                    "text": f"*({count} 位成員回覆「{sample_noise}」或表情確認)*",
                    "is_summary": True,
                    "count": count
                }
                result.append(summary_msg)
            else:
                result.extend(noise_buffer)
            noise_buffer = []
            result.append(msg)

    if len(noise_buffer) >= min_streak:
        count = len(noise_buffer)
        sample_noise = noise_buffer[0].get("text", "收到")
        result.append({
            "sender": "系統/彙整",
            "text": f"*({count} 位成員回覆「{sample_noise}」或表情確認)*",
            "is_summary": True,
            "count": count
        })
    else:
        result.extend(noise_buffer)

    return result


def mask_pii(text: str) -> str:
    """
    Mask personally identifiable information (PII) including phone numbers,
    Chinese national IDs, and API secret keys.
    """
    if not text:
        return ""

    # Mask Phone Numbers (e.g. 13812345678 -> 138****5678)
    masked = PHONE_CN_RE.sub(r'\1****\3', text)

    # Mask ID Cards (e.g. 110101199003072345 -> 110101********2345)
    masked = ID_CARD_CN_RE.sub(r'\1********\2', masked)

    # Mask API Keys
    masked = API_KEY_RE.sub(r'[API_KEY_HIDDEN]', masked)

    return masked
