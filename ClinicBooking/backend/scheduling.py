"""Time-slot logic. A visit is always VISIT_MINUTES long; services add no time."""
from datetime import date, datetime

from config import VISIT_MINUTES
from db import ACTIVE


def to_min(t: str) -> int:
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def to_hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def free_slots(db, doctor_id: int, d: str) -> list[str]:
    """Free start times for doctor on date d (YYYY-MM-DD)."""
    day = datetime.strptime(d, "%Y-%m-%d")
    blocks = db.execute("SELECT start_time,end_time FROM schedules WHERE doctor_id=? AND day=?",
                        (doctor_id, day.strftime("%A"))).fetchall()
    booked = [to_min(r["time"]) for r in db.execute(
        f"SELECT time FROM appointments WHERE doctor_id=? AND date=? AND status IN {ACTIVE}",
        (doctor_id, d))]

    now_min = None
    if day.date() == date.today():
        n = datetime.now()
        now_min = n.hour * 60 + n.minute

    slots = set()
    for b in blocks:
        cur, end = to_min(b["start_time"]), to_min(b["end_time"])
        while cur + VISIT_MINUTES <= end:
            clash = any(cur < s + VISIT_MINUTES and cur + VISIT_MINUTES > s for s in booked)
            if not clash and (now_min is None or cur > now_min):
                slots.add(cur)
            cur += VISIT_MINUTES
    return [to_hhmm(m) for m in sorted(slots)]
