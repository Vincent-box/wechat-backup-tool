from datetime import datetime, date, timedelta
from typing import Tuple

def resolve_date_range(
    yesterday: bool = False,
    today: bool = False,
    days: int | None = None,
    date_str: str | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    reference_date: date | None = None
) -> Tuple[int, int, str]:
    """
    解析查詢時間區間，回傳 (start_timestamp, end_timestamp, description_text)
    """
    ref_d = reference_date or date.today()

    if date_str:
        try:
            d = datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
        except ValueError:
            raise ValueError(f"無效的日期格式 '{date_str}'，請使用 YYYY-MM-DD 格式。")
        start_dt = datetime(d.year, d.month, d.day, 0, 0, 0)
        end_dt = datetime(d.year, d.month, d.day, 23, 59, 59)
        desc = f"指定日期 {d.strftime('%Y-%m-%d')}"
        return int(start_dt.timestamp()), int(end_dt.timestamp()), desc

    if start_date or end_date:
        if not (start_date and end_date):
            raise ValueError("請同時指定 --start-date 與 --end-date。")
        try:
            s_d = datetime.strptime(start_date.strip(), "%Y-%m-%d").date()
            e_d = datetime.strptime(end_date.strip(), "%Y-%m-%d").date()
        except ValueError:
            raise ValueError("無效的日期格式，請使用 YYYY-MM-DD 格式。")
        
        if s_d > e_d:
            raise ValueError(f"起始日期 ({start_date}) 不得晚於結束日期 ({end_date})。")
        
        start_dt = datetime(s_d.year, s_d.month, s_d.day, 0, 0, 0)
        end_dt = datetime(e_d.year, e_d.month, e_d.day, 23, 59, 59)
        desc = f"自訂區間 {s_d.strftime('%Y-%m-%d')} ~ {e_d.strftime('%Y-%m-%d')}"
        return int(start_dt.timestamp()), int(end_dt.timestamp()), desc

    if days is not None and days > 0:
        s_d = ref_d - timedelta(days=days - 1)
        start_dt = datetime(s_d.year, s_d.month, s_d.day, 0, 0, 0)
        end_dt = datetime(ref_d.year, ref_d.month, ref_d.day, 23, 59, 59)
        desc = f"最近 {days} 天 ({s_d.strftime('%Y-%m-%d')} ~ {ref_d.strftime('%Y-%m-%d')})"
        return int(start_dt.timestamp()), int(end_dt.timestamp()), desc

    if today:
        start_dt = datetime(ref_d.year, ref_d.month, ref_d.day, 0, 0, 0)
        end_dt = datetime(ref_d.year, ref_d.month, ref_d.day, 23, 59, 59)
        desc = f"今天 ({ref_d.strftime('%Y-%m-%d')})"
        return int(start_dt.timestamp()), int(end_dt.timestamp()), desc

    # 預設為昨天
    y_d = ref_d - timedelta(days=1)
    start_dt = datetime(y_d.year, y_d.month, y_d.day, 0, 0, 0)
    end_dt = datetime(y_d.year, y_d.month, y_d.day, 23, 59, 59)
    desc = f"昨天 ({y_d.strftime('%Y-%m-%d')})"
    return int(start_dt.timestamp()), int(end_dt.timestamp()), desc

def format_timestamp(ts: int, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    """將 Unix timestamp 轉換為格式化字串"""
    try:
        return datetime.fromtimestamp(ts).strftime(fmt)
    except Exception:
        return str(ts)
