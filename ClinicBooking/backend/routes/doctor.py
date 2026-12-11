from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

import workflow
from config import WEEKDAYS
from db import get_db
from queries import SERVICES_COLS
from security import login_required

bp = Blueprint("doctor", __name__, url_prefix="/doctor")


def my_doctor():
    r = get_db().execute("SELECT id, fee FROM doctors WHERE user_id=?", (session["uid"],)).fetchone()
    if not r:
        abort(404)
    return r


@bp.route("/")
@login_required("doctor")
def dashboard():
    doc = my_doctor()
    db = get_db()
    flt = request.args.get("status", "")
    sql = f"""SELECT a.*, p.name AS patient, {SERVICES_COLS}
              FROM appointments a JOIN users p ON p.id=a.patient_id WHERE a.doctor_id=?"""
    args = [doc["id"]]
    if flt in ("pending", "accepted", "completed"):
        sql += " AND a.status=?"
        args.append(flt)
    rows = db.execute(sql + " ORDER BY a.date, a.time", args).fetchall()
    pending = db.execute("SELECT COUNT(*) FROM appointments WHERE doctor_id=? AND status='pending'",
                         (doc["id"],)).fetchone()[0]
    ready = db.execute("SELECT COUNT(*) FROM appointments WHERE doctor_id=? AND status='accepted'",
                       (doc["id"],)).fetchone()[0]
    sched = {d: [] for d in WEEKDAYS}
    for s in db.execute("SELECT * FROM schedules WHERE doctor_id=? ORDER BY start_time", (doc["id"],)):
        sched.setdefault(s["day"], []).append(s)
    return render_template("doctor/dashboard.html", rows=rows, sched=sched, fee=doc["fee"],
                           pending=pending, ready=ready, flt=flt)


@bp.route("/complete-visit/<int:aid>", methods=["GET", "POST"])
@login_required("doctor")
def complete_visit(aid):
    db = get_db()
    appt = db.execute(f"""SELECT a.*, p.name AS patient, p.email AS patient_email, {SERVICES_COLS}
                          FROM appointments a JOIN users p ON p.id=a.patient_id
                          WHERE a.id=? AND a.doctor_id=?""", (aid, my_doctor()["id"])).fetchone()
    if not appt:
        flash("Appointment not found.", "danger")
        return redirect(url_for("doctor.dashboard"))
    if appt["status"] == "completed":
        flash("This visit is already completed.", "info")
        return redirect(url_for("doctor.dashboard"))
    if appt["status"] != "accepted":
        flash("The clinic admin has to accept this appointment before you can complete the visit.", "danger")
        return redirect(url_for("doctor.dashboard"))

    if request.method == "POST":
        diagnosis = request.form.get("diagnosis", "").strip()
        if not diagnosis:
            flash("Write a diagnosis to complete the visit.", "danger")
        elif workflow.complete(db, appt, diagnosis, request.form.get("prescription", "").strip(),
                               request.form.get("notes", "").strip()):
            flash("Visit completed.", "success")
            return redirect(url_for("doctor.dashboard"))
        else:
            flash("This visit couldn't be completed. Refresh and try again.", "danger")
    return render_template("doctor/complete_visit.html", a=appt)
