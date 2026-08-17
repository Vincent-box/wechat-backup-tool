import typer
from typing import Optional
from pathlib import Path
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from wechat_backup.date_filter import resolve_date_range
from wechat_backup.db_reader import WeChatDBReader
from wechat_backup.exporters.markdown import MarkdownExporter
from wechat_backup.exporters.sanitizer import sanitize_filename

app = typer.Typer(
    name="wechat-backup",
    help="微信聊天記錄備份與知識庫 Markdown 導出工具 (支援 Obsidian / 第二大腦 / LLM RAG)",
    add_completion=False
)
console = Console()

@app.command()
def export(
    yesterday: bool = typer.Option(False, "--yesterday", "-y", help="導出昨天的聊天記錄 (預設)"),
    today: bool = typer.Option(False, "--today", "-t", help="導出今天的聊天記錄"),
    days: Optional[int] = typer.Option(None, "--days", "-d", help="導出最近 N 天的聊天記錄"),
    date: Optional[str] = typer.Option(None, "--date", help="導出指定日期的聊天記錄 (YYYY-MM-DD)"),
    start_date: Optional[str] = typer.Option(None, "--start-date", help="自訂區間起始日期 (YYYY-MM-DD)"),
    end_date: Optional[str] = typer.Option(None, "--end-date", help="自訂區間結束日期 (YYYY-MM-DD)"),
    chat: Optional[str] = typer.Option(None, "--chat", "-c", help="按聯絡人或群聊名稱/wxid 進行模糊過濾"),
    output: Path = typer.Option(Path("./knowledge"), "--output", "-o", help="導出目錄路徑"),
    format: str = typer.Option("markdown", "--format", "-f", help="導出格式: markdown (各會話獨立檔), rollup (每日彙整單檔)"),
    exclude_official: bool = typer.Option(True, "--exclude-official/--include-official", help="是否排除公眾號與服務號"),
    mask_pii: bool = typer.Option(False, "--mask-pii", help="是否脫敏手機號、身分證等敏感隱私資訊"),
    filter_noise: bool = typer.Option(True, "--filter-noise/--no-filter-noise", help="是否折疊連續的『收到』『+1』確認型灌水訊息"),
    db_dir: Optional[Path] = typer.Option(None, "--db-dir", help="指定解密後的微信資料庫目錄路徑")
):
    """
    導出微信聊天記錄至 Markdown 筆記（支援個人會話筆記或每日彙整）
    """
    try:
        # Resolve time range
        start_ts, end_ts, date_desc = resolve_date_range(
            yesterday=yesterday,
            today=today,
            days=days,
            date_str=date,
            start_date=start_date,
            end_date=end_date
        )
    except ValueError as e:
        console.print(f"[bold red]❌ 時間參數錯誤:[/bold red] {e}")
        raise typer.Exit(code=1)

    console.print(Panel(
        f"[bold cyan]🔍 開始導出微信聊天記錄[/bold cyan]\n"
        f"📅 時間區間: [yellow]{date_desc}[/yellow]\n"
        f"📂 輸出目錄: [green]{output}[/green]\n"
        f"📝 導出格式: [magenta]{format}[/magenta]\n"
        f"🛡️ 隱私脫敏: {'[green]開啟[/green]' if mask_pii else '[dim]關閉[/dim]'} | "
        f"🧹 噪聲折疊: {'[green]開啟[/green]' if filter_noise else '[dim]關閉[/dim]'}",
        title="WeChat Backup Tool"
    ))

    try:
        reader = WeChatDBReader(base_dir=str(db_dir) if db_dir else None)
        sessions = reader.fetch_messages_by_timerange(
            start_ts=start_ts,
            end_ts=end_ts,
            chat_filter=chat,
            exclude_official=exclude_official
        )
    except Exception as e:
        console.print(f"[bold red]❌ 資料庫讀取失敗:[/bold red] {e}")
        raise typer.Exit(code=1)

    if not sessions:
        console.print(f"[yellow]⚠️ 在 {date_desc} 期間未找到任何聊天訊息。[/yellow]")
        return

    total_msgs = sum(len(s.messages) for s in sessions)
    console.print(f"✨ 成功讀取 [bold green]{len(sessions)}[/bold green] 個會話，共計 [bold green]{total_msgs}[/bold green] 條訊息。\n")

    exporter = MarkdownExporter(
        output_dir=output,
        mask_pii_enabled=mask_pii,
        filter_noise=filter_noise
    )

    if format.lower() == "rollup":
        file_path = exporter.export_daily_rollup(sessions, date_str=date_desc)
        console.print(f"✅ [bold green]每日彙整筆記已生成:[/bold green] [underline]{file_path}[/underline]")
    else:
        exported_files = exporter.export_sessions(sessions, date_desc=date_desc)
        console.print(f"✅ [bold green]已生成 {len(exported_files)} 個會話筆記於:[/bold green] [underline]{output / 'chats'}[/underline]")

    # Print summary table
    table = Table(title="導出會話統計", show_header=True, header_style="bold magenta")
    table.add_column("會話名稱", style="cyan")
    table.add_column("類型", style="green")
    table.add_column("訊息數", justify="right", style="yellow")

    for s in sessions[:15]:
        stype = "群聊" if s.is_chatroom else ("企微" if s.is_openim else "個人")
        table.add_row(s.display_name, stype, str(len(s.messages)))

    if len(sessions) > 15:
        table.add_row(f"... 以及其他 {len(sessions) - 15} 個會話", "-", "-")

    console.print(table)


@app.command()
def list_chats(
    db_dir: Optional[Path] = typer.Option(None, "--db-dir", help="指定解密後的微信資料庫目錄路徑"),
    filter_text: Optional[str] = typer.Option(None, "--filter", "-f", help="按名稱模糊過濾")
):
    """
    列出所有可識別的微信聯絡人與群組清單
    """
    try:
        reader = WeChatDBReader(base_dir=str(db_dir) if db_dir else None)
        contacts = reader.load_contacts()
    except Exception as e:
        console.print(f"[bold red]❌ 讀取通訊錄失敗:[/bold red] {e}")
        raise typer.Exit(code=1)

    table = Table(title=f"微信聯絡人與群組 (共 {len(contacts)} 個)", show_header=True)
    table.add_column("顯示名稱", style="cyan")
    table.add_column("Username / wxid", style="dim")
    table.add_column("類型", style="green")

    filter_lower = filter_text.strip().lower() if filter_text else None
    count = 0
    for uname, session in contacts.items():
        if filter_lower and filter_lower not in session.display_name.lower() and filter_lower not in uname.lower():
            continue
        stype = "群聊" if session.is_chatroom else ("公眾號" if session.is_official else ("企微" if session.is_openim else "好友"))
        table.add_row(session.display_name, uname, stype)
        count += 1
        if count >= 50:
            table.add_row("... (僅顯示前 50 條)", "...", "...")
            break

    console.print(table)


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context):
    """預設顯示幫助或提示"""
    if ctx.invoked_subcommand is None:
        console.print("[bold cyan]WeChat Backup Tool[/bold cyan] — 請輸入 [yellow]wechat-backup export --help[/yellow] 查看導出說明。")
