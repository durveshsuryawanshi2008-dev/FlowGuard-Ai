"""Timezone-aware date filtering utilities for FlowGuard AI (Asia/Kolkata IST)."""

from datetime import datetime, time, timedelta, timezone
from typing import Optional, Tuple

try:
    from zoneinfo import ZoneInfo
    IST = ZoneInfo("Asia/Kolkata")
except Exception:  # pragma: no cover
    IST = timezone(timedelta(hours=5, minutes=30))


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def now_utc_iso() -> str:
    return now_utc().replace(microsecond=0).isoformat().replace("+00:00", "Z")


def now_ist() -> datetime:
    return datetime.now(IST)


def parse_to_ist(ts_str: str) -> Optional[datetime]:
    """Parse an ISO timestamp string (naive treated as UTC) into Asia/Kolkata datetime."""
    if not ts_str:
        return None
    cleaned = str(ts_str).strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        try:
            dt = datetime.strptime(cleaned[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            try:
                dt = datetime.strptime(cleaned[:10], "%Y-%m-%d")
            except ValueError:
                return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST)


def to_utc_iso_bound(dt_ist: datetime) -> str:
    """Convert an IST datetime boundary to a comparable ISO string (YYYY-MM-DDTHH:MM:SS)."""
    return dt_ist.astimezone(timezone.utc).replace(microsecond=0, tzinfo=None).isoformat()


def resolve_date_range(
    preset: Optional[str],
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    reference_ist: Optional[datetime] = None,
) -> Tuple[Optional[datetime], Optional[datetime], str]:
    """Resolve a date filter preset into inclusive [start_ist, end_ist] bounds in Asia/Kolkata.

    Presets:
        - all / None: no bounds
        - today: 00:00:00 IST today -> 23:59:59 IST today
        - yesterday: 00:00:00 IST yesterday -> 23:59:59 IST yesterday
        - this_week: Monday 00:00:00 IST of current calendar week -> 23:59:59 IST today
        - last_7_days: Rolling 7-day window ending now (today-6d 00:00:00 IST -> today 23:59:59 IST)
        - last_30_days: Rolling 30-day window (today-29d 00:00:00 IST -> today 23:59:59 IST)
        - custom: explicit start_date / end_date (YYYY-MM-DD) interpreted in Asia/Kolkata
    """
    ref = (reference_ist or now_ist()).astimezone(IST)
    today_start = datetime.combine(ref.date(), time.min, tzinfo=IST)
    today_end = datetime.combine(ref.date(), time.max, tzinfo=IST)

    key = (preset or "all").strip().lower()
    if key == "all" or key == "":
        return None, None, "all"
    if key == "today":
        return today_start, today_end, "today"
    if key == "yesterday":
        y = ref.date() - timedelta(days=1)
        return datetime.combine(y, time.min, tzinfo=IST), datetime.combine(y, time.max, tzinfo=IST), "yesterday"
    if key == "this_week":
        # Monday = 0 .. Sunday = 6 (ISO calendar week in Asia/Kolkata)
        monday = ref.date() - timedelta(days=ref.weekday())
        return datetime.combine(monday, time.min, tzinfo=IST), today_end, "this_week"
    if key == "last_7_days":
        # Rolling 7 calendar days including today (distinct from calendar This Week!)
        start = ref.date() - timedelta(days=6)
        return datetime.combine(start, time.min, tzinfo=IST), today_end, "last_7_days"
    if key == "last_30_days":
        start = ref.date() - timedelta(days=29)
        return datetime.combine(start, time.min, tzinfo=IST), today_end, "last_30_days"
    if key == "last_90_days":
        start = ref.date() - timedelta(days=89)
        return datetime.combine(start, time.min, tzinfo=IST), today_end, "last_90_days"
    if key == "this_month":
        month_start = ref.date().replace(day=1)
        return datetime.combine(month_start, time.min, tzinfo=IST), today_end, "this_month"
    if key == "custom":
        s_dt = None
        e_dt = None
        if start_date:
            s_dt = datetime.combine(datetime.strptime(start_date[:10], "%Y-%m-%d").date(), time.min, tzinfo=IST)
        if end_date:
            e_dt = datetime.combine(datetime.strptime(end_date[:10], "%Y-%m-%d").date(), time.max, tzinfo=IST)
        return s_dt, e_dt, "custom"
    return None, None, "all"


def previous_comparable_period(
    s_ist: Optional[datetime],
    e_ist: Optional[datetime],
    preset: str,
) -> Tuple[Optional[datetime], Optional[datetime]]:
    """Compute the immediately preceding comparable window in Asia/Kolkata."""
    if not s_ist or not e_ist:
        return None, None
    span_days = max(1, (e_ist.date() - s_ist.date()).days + 1)
    if preset == "this_month":
        prev_end = datetime.combine(s_ist.date() - timedelta(days=1), time.max, tzinfo=IST)
        prev_start = datetime.combine(prev_end.date().replace(day=1), time.min, tzinfo=IST)
        return prev_start, prev_end
    prev_end_date = s_ist.date() - timedelta(days=1)
    prev_start_date = prev_end_date - timedelta(days=span_days - 1)
    return (
        datetime.combine(prev_start_date, time.min, tzinfo=IST),
        datetime.combine(prev_end_date, time.max, tzinfo=IST),
    )
