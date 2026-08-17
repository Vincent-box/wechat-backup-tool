import pytest
from datetime import datetime, date
from wechat_backup.date_filter import resolve_date_range, format_timestamp

def test_resolve_date_range_yesterday():
    # Mock reference date
    ref_date = date(2026, 8, 17)
    start_ts, end_ts, desc = resolve_date_range(yesterday=True, reference_date=ref_date)
    start_dt = datetime.fromtimestamp(start_ts)
    end_dt = datetime.fromtimestamp(end_ts)
    
    assert start_dt.year == 2026 and start_dt.month == 8 and start_dt.day == 16
    assert start_dt.hour == 0 and start_dt.minute == 0 and start_dt.second == 0
    assert end_dt.year == 2026 and end_dt.month == 8 and end_dt.day == 16
    assert end_dt.hour == 23 and end_dt.minute == 59 and end_dt.second == 59
    assert "2026-08-16" in desc

def test_resolve_date_range_today():
    ref_date = date(2026, 8, 17)
    start_ts, end_ts, desc = resolve_date_range(today=True, reference_date=ref_date)
    start_dt = datetime.fromtimestamp(start_ts)
    end_dt = datetime.fromtimestamp(end_ts)
    
    assert start_dt.day == 17
    assert end_dt.day == 17
    assert "2026-08-17" in desc

def test_resolve_date_range_days():
    ref_date = date(2026, 8, 17)
    start_ts, end_ts, desc = resolve_date_range(days=3, reference_date=ref_date)
    start_dt = datetime.fromtimestamp(start_ts)
    end_dt = datetime.fromtimestamp(end_ts)
    
    assert start_dt.day == 15
    assert end_dt.day == 17
    assert "3 天" in desc or "2026-08-15" in desc

def test_resolve_date_range_specific_date():
    start_ts, end_ts, desc = resolve_date_range(date_str="2026-08-10")
    start_dt = datetime.fromtimestamp(start_ts)
    end_dt = datetime.fromtimestamp(end_ts)
    
    assert start_dt.day == 10
    assert end_dt.day == 10
    assert "2026-08-10" in desc

def test_resolve_date_range_custom_interval():
    start_ts, end_ts, desc = resolve_date_range(start_date="2026-08-01", end_date="2026-08-16")
    start_dt = datetime.fromtimestamp(start_ts)
    end_dt = datetime.fromtimestamp(end_ts)
    
    assert start_dt.day == 1
    assert end_dt.day == 16

def test_resolve_date_range_invalid_order():
    with pytest.raises(ValueError):
        resolve_date_range(start_date="2026-08-20", end_date="2026-08-10")

def test_format_timestamp():
    ts = 1786252676
    formatted = format_timestamp(ts)
    assert "2026" in formatted
