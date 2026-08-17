import pytest
from typer.testing import CliRunner
from wechat_backup.cli import app

runner = CliRunner()

def test_cli_help():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "WeChat" in result.output or "wechat-backup" in result.output or "Usage" in result.output

def test_cli_export_help():
    result = runner.invoke(app, ["export", "--help"])
    assert result.exit_code == 0
    assert "--yesterday" in result.output
    assert "--format" in result.output
    assert "--output" in result.output

def test_cli_list_chats_help():
    result = runner.invoke(app, ["list-chats", "--help"])
    assert result.exit_code == 0
