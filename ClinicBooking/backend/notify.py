"""In-site notifications for patients: stored events + live appointment reminders."""
from datetime import date, datetime, timedelta

from config import VISIT_MINUTES


def _fmt_day(d: str) -> str:
    try:
        return datetime.strptime(d, "%Y-%m-%d").strftime("%a, %d %b")
    except ValueError:
        return d


def push(db, user_id: int, kind: str, message: str, appointment_id=None):
    db.execute("INSERT INTO notifications(user_id,kind,message,appointment_id) VALUES(?,?,?,?)",
               (user_id, kind, message, appointment_id))


def unread_count(db, user_id: int) -> int:
    return db.execute("SELECT COUNT(*) FROM notifications WHERE user_id=? AND is_read=0",
                      (user_id,)).fetchone()[0]


def relative_label(d: str) -> str:
    try:
        delta = (datetime.strptime(d, "%Y-%m-%d").date() - date.today()).days
    except ValueError:
        return d
    if delta == 0:
        return "Today"
    if delta == 1:
        return "Tomorrow"
    return f"In {delta} days" if delta > 1 else _fmt_day(d)


def upcoming(db, user_id: int, limit=10):
    """Next appointments that are still pending or accepted."""
    today = date.today().isoformat()
    rows = db.execute("""SELECT a.id, a.date, a.time, a.status, u.name AS doctor, sp.name AS specialty
                         FROM appointments a JOIN doctors d ON d.id=a.doctor_id
                         JOIN users u ON u.id=d.user_id JOIN specialties sp ON sp.id=d.specialty_id
                         WHERE a.patient_id=? AND a.date>=? AND a.status IN ('pending','accepted','confirmed')
                         ORDER BY a.date, a.time LIMIT ?""", (user_id, today, limit)).fetchall()
    return [dict(r, label=relative_label(r["date"])) for r in rows]


def reminders(db, user_id: int):
    """Live reminders: appointments happening today or tomorrow (one day before the visit)."""
    out = []
    for a in upcoming(db, user_id, limit=50):
        if a["label"] not in ("Today", "Tomorrow"):
            continue
        end = datetime.strptime(a["time"], "%H:%M") + timedelta(minutes=VISIT_MINUTES)
        when = "today" if a["label"] == "Today" else "tomorrow"
        text = (f"Reminder: your appointment with {a['doctor']} is {when} at "
                f"{a['time']} – {end.strftime('%H:%M')}.")
        if a["status"] == "pending":
            text += " It is still waiting for the clinic to approve it."
        out.append({"id": a["id"], "message": text, "when": a["label"]})
    return out
