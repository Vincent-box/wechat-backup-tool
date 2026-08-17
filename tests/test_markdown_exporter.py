import pytest
from pathlib import Path
import tempfile
from wechat_backup.models import ChatMessage, ChatSession, MessageType
from wechat_backup.exporters.markdown import MarkdownExporter

@pytest.fixture
def sample_sessions():
    m1 = ChatMessage(
        local_id=1, local_type=1, msg_type=MessageType.TEXT,
        create_time=1786252676, status=2, is_sent_by_me=True,
        display_text="你好，這是第一條測試訊息。"
    )
    m2 = ChatMessage(
        local_id=2, local_type=1, msg_type=MessageType.TEXT,
        create_time=1786252700, status=3, is_sent_by_me=False,
        display_text="收到，我是張總，關於 Issue #101 請處理 13812345678",
        sender_name="張總", sender_id="wxid_boss"
    )
    s1 = ChatSession(
        username="wxid_boss",
        display_name='張總: "商務專案" [急]',
        is_chatroom=False,
        messages=[m1, m2]
    )

    m3 = ChatMessage(
        local_id=3, local_type=49, msg_type=MessageType.QUOTE,
        create_time=1786252800, status=3, is_sent_by_me=False,
        display_text="確認通過", quote_title="確認通過",
        quote_refer={"displayname": "我", "content": "你好，這是第一條測試訊息。"},
        sender_name="李經理", sender_id="wxid_lee"
    )
    s2 = ChatSession(
        username="99999@chatroom",
        display_name="2026/光伏技術組:討論",
        is_chatroom=True,
        messages=[m3]
    )
    return [s1, s2]

def test_export_sessions_markdown_files(sample_sessions):
    with tempfile.TemporaryDirectory() as tmpdir:
        exporter = MarkdownExporter(
            output_dir=tmpdir,
            mask_pii_enabled=True,
            filter_noise=True
        )
        exported_files = exporter.export_sessions(sample_sessions, date_desc="2026-08-16")
        
        assert len(exported_files) == 2
        for fpath in exported_files:
            assert fpath.exists()
            content = fpath.read_text(encoding="utf-8")
            # Frontmatter check
            assert content.startswith("---\n")
            assert "tags:" in content
        
        combined_text = "\n".join(f.read_text(encoding="utf-8") for f in exported_files)
        assert "\\#101" in combined_text
        assert "13812345678" not in combined_text
        assert "138****5678" in combined_text

def test_export_daily_rollup(sample_sessions):
    with tempfile.TemporaryDirectory() as tmpdir:
        exporter = MarkdownExporter(output_dir=tmpdir)
        rollup_file = exporter.export_daily_rollup(sample_sessions, date_str="2026-08-16")
        
        assert rollup_file.exists()
        content = rollup_file.read_text(encoding="utf-8")
        assert "# 📅 微信對話彙整 (2026-08-16)" in content
        assert "## 💬 張總" in content
        assert "## 👥 2026_光伏技術組_討論" in content or "光伏技術組" in content
        assert "確認通過" in content

def test_export_idempotency(sample_sessions):
    with tempfile.TemporaryDirectory() as tmpdir:
        exporter = MarkdownExporter(output_dir=tmpdir)
        # First export
        files1 = exporter.export_sessions(sample_sessions, date_desc="2026-08-16")
        size1 = files1[0].stat().st_size
        
        # Second export of identical data
        files2 = exporter.export_sessions(sample_sessions, date_desc="2026-08-16")
        size2 = files2[0].stat().st_size
        
        # Must not duplicate messages
        assert size1 == size2
