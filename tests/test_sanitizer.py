import pytest
from wechat_backup.exporters.sanitizer import (
    sanitize_filename,
    escape_markdown_text,
    escape_obsidian_tags,
    format_yaml_frontmatter,
    collapse_chat_noise,
    mask_pii
)

def test_sanitize_filename_illegal_chars():
    dirty = '專案/組\\討論:2026*急?「合約」<v1>|發布\x00'
    clean = sanitize_filename(dirty)
    for c in ['/', '\\', ':', '*', '?', '<', '>', '|', '\x00']:
        assert c not in clean
    assert "專案_組_討論_2026_急_「合約」_v1__發布" in clean

def test_sanitize_filename_truncation():
    super_long = "這是一個非常非常非常非常非常非常非常非常非常非常非常非常非常非常非常非常非常非常非常長群組名稱超過六十四個字元的超級微信群聊"
    clean = sanitize_filename(super_long, max_len=40)
    assert len(clean) <= 40
    # Must end with hash suffix for uniqueness
    assert "_" in clean

def test_sanitize_filename_empty_or_whitespace():
    assert sanitize_filename("") == "unnamed_chat"
    assert sanitize_filename("   ") == "unnamed_chat"

def test_escape_markdown_text_pipe_and_html():
    raw = "數據分析 | Q1營收 <script>alert(1)</script> 測試 &amp; 成功"
    escaped = escape_markdown_text(raw)
    assert "\\|" in escaped or "&#124;" in escaped
    assert "<script>" not in escaped
    assert "&lt;script&gt;" in escaped or "script" in escaped

def test_escape_markdown_code_fences():
    # If text has ``` inside, wrap or escape appropriately
    raw = "以下是代碼：\n```python\nprint('hello')\n```\n結束"
    escaped = escape_markdown_text(raw)
    # Check that inner triple backticks don't break simple markdown parsers
    assert "```python" not in escaped or "\\`\\`\\`" in escaped or "````" in escaped

def test_escape_obsidian_tags():
    raw = "請修復 Issue #123 和 #TODO 項目，還有 #C4D 模型"
    escaped = escape_obsidian_tags(raw)
    assert "\\#123" in escaped
    assert "\\#TODO" in escaped
    assert "\\#C4D" in escaped

def test_format_yaml_frontmatter():
    data = {
        "title": '儲能: "2026專案" [急]',
        "date": "2026-08-16",
        "participants_count": 15,
        "is_chatroom": True,
        "tags": ["wechat/chat", "project/solar"]
    }
    yaml_str = format_yaml_frontmatter(data)
    assert yaml_str.startswith("---\n")
    assert yaml_str.endswith("\n---\n")
    assert 'title: "儲能: \\"2026專案\\" [急]"' in yaml_str or 'title: \'儲能: "2026專案" [急]\'' in yaml_str
    assert 'date: "2026-08-16"' in yaml_str or 'date: 2026-08-16' in yaml_str
    assert "participants_count: 15" in yaml_str

def test_collapse_chat_noise():
    messages = [
        {"sender": "UserA", "text": "下午兩點開會"},
        {"sender": "UserB", "text": "收到"},
        {"sender": "UserC", "text": "收到"},
        {"sender": "UserD", "text": "收到"},
        {"sender": "UserE", "text": "+1"},
        {"sender": "UserF", "text": "會議室改到 302"},
    ]
    collapsed = collapse_chat_noise(messages, min_streak=3)
    assert len(collapsed) == 3
    assert collapsed[0]["text"] == "下午兩點開會"
    assert "4 位成員回覆" in collapsed[1]["text"]
    assert collapsed[2]["text"] == "會議室改到 302"

def test_mask_pii():
    text = "請聯絡王經理 13812345678 或 18600001111，身分證是 110101199003072345，Key 是 sk-ant-api03-abcdef1234567890abcdef1234567890"
    masked = mask_pii(text)
    assert "13812345678" not in masked
    assert "138****5678" in masked or "[手機號碼***]" in masked
    assert "110101199003072345" not in masked
    assert "sk-ant-api03-abcdef1234567890abcdef1234567890" not in masked
