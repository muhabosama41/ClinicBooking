"""Loyalty points: earn on completed visits, redeem as a discount at booking."""
from config import POINTS_PER_VISIT


def balance(db, user_id: int) -> int:
    return db.execute("SELECT COALESCE(SUM(points),0) FROM points_ledger WHERE user_id=?",
                      (user_id,)).fetchone()[0]


def redeem(db, user_id: int, appointment_id: int, points: int):
    if points > 0:
        db.execute("""INSERT INTO points_ledger(user_id,appointment_id,points,kind,note)
                      VALUES(?,?,?,'redeem','Used as a discount on a booking')""",
                   (user_id, appointment_id, -points))


def award_visit(db, appt) -> int:
    """Give points for a completed visit (once per appointment). Returns points granted."""
    exists = db.execute("SELECT 1 FROM points_ledger WHERE appointment_id=? AND kind='earn'",
                        (appt["id"],)).fetchone()
    if exists:
        return 0
    db.execute("""INSERT INTO points_ledger(user_id,appointment_id,points,kind,note)
                  VALUES(?,?,?,'earn','Completed visit')""",
               (appt["patient_id"], appt["id"], POINTS_PER_VISIT))
    return POINTS_PER_VISIT


def refund(db, appt) -> int:
    """Give redeemed points back when a booking is cancelled or rejected (once)."""
    used = appt["points_used"] or 0
    if used <= 0:
        return 0
    done = db.execute("SELECT 1 FROM points_ledger WHERE appointment_id=? AND kind='refund'",
                      (appt["id"],)).fetchone()
    if done:
        return 0
    db.execute("""INSERT INTO points_ledger(user_id,appointment_id,points,kind,note)
                  VALUES(?,?,?,'refund','Booking cancelled or rejected')""",
               (appt["patient_id"], appt["id"], used))
    return used
