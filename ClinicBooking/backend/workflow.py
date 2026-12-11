"""Appointment status changes that touch several tables (points, notifications)."""
from datetime import datetime

import loyalty
import notify


def _label(a):
    try:
        day = datetime.strptime(a["date"], "%Y-%m-%d").strftime("%a, %d %b")
    except ValueError:
        day = a["date"]
    return f"{day} at {a['time']}"


def decide(db, appointment_id: int, decision: str) -> bool:
    """Admin accepts or rejects a pending appointment. Returns True if it changed."""
    assert decision in ("accepted", "rejected")
    a = db.execute("""SELECT a.*, u.name AS doctor FROM appointments a
                      JOIN doctors d ON d.id=a.doctor_id JOIN users u ON u.id=d.user_id
                      WHERE a.id=?""", (appointment_id,)).fetchone()
    if not a or a["status"] != "pending":
        return False
    db.execute("UPDATE appointments SET status=? WHERE id=? AND status='pending'", (decision, appointment_id))
    if decision == "accepted":
        notify.push(db, a["patient_id"], "accepted",
                    f"Your appointment with {a['doctor']} on {_label(a)} was accepted.", a["id"])
    else:
        back = loyalty.refund(db, a)
        msg = f"Your appointment with {a['doctor']} on {_label(a)} was rejected."
        if back:
            msg += f" {back} points were returned to your balance."
        notify.push(db, a["patient_id"], "rejected", msg, a["id"])
    db.commit()
    return True


def complete(db, appt, diagnosis, prescription, notes) -> bool:
    """Doctor completes an accepted visit; the patient earns loyalty points."""
    r = db.execute("""UPDATE appointments SET diagnosis=?, prescription=?, notes=?, status='completed'
                      WHERE id=? AND doctor_id=? AND status='accepted'""",
                   (diagnosis, prescription, notes, appt["id"], appt["doctor_id"]))
    if not r.rowcount:
        db.rollback()
        return False
    earned = loyalty.award_visit(db, appt)
    doc = db.execute("""SELECT u.name FROM doctors d JOIN users u ON u.id=d.user_id WHERE d.id=?""",
                     (appt["doctor_id"],)).fetchone()["name"]
    msg = f"Your visit with {doc} is complete. Your diagnosis is in Medical history."
    if earned:
        msg += f" You earned {earned} loyalty points."
    notify.push(db, appt["patient_id"], "completed", msg, appt["id"])
    db.commit()
    return True


def cancel_by_patient(db, appointment_id: int, patient_id: int) -> bool:
    a = db.execute("SELECT * FROM appointments WHERE id=? AND patient_id=?",
                   (appointment_id, patient_id)).fetchone()
    if not a or a["status"] not in ("pending", "accepted"):
        return False
    db.execute("UPDATE appointments SET status='cancelled' WHERE id=?", (appointment_id,))
    loyalty.refund(db, a)
    db.commit()
    return True
