import sqlite3
from datetime import date, datetime

from flask import (Blueprint, abort, flash, jsonify, redirect, render_template, request,
                   session, url_for)

import loyalty
import notify
import pricing
import workflow
from config import POINTS_PER_VISIT, POINT_VALUE_EGP, VISIT_MINUTES
from db import get_db
from queries import SERVICES_COLS, appointment_services
from scheduling import free_slots
from security import login_required

bp = Blueprint("patient", __name__)


@bp.route("/doctors")
@login_required("patient")
def doctors():
    sp = request.args.get("specialty", "")
    sql = """SELECT d.id, u.name, s.name AS specialty, d.bio, d.fee, d.experience
             FROM doctors d JOIN users u ON u.id=d.user_id
             JOIN specialties s ON s.id=d.specialty_id"""
    args = ()
    if sp.isdigit():
        sql += " WHERE s.id=?"
        args = (int(sp),)
    db = get_db()
    return render_template("patient/doctors.html",
                           doctors=db.execute(sql + " ORDER BY u.name", args).fetchall(),
                           specialties=db.execute("SELECT * FROM specialties ORDER BY name").fetchall(),
                           sp=sp)


@bp.route("/book/coupon-check")
@login_required("patient")
def coupon_check():
    """Used by the booking page to validate a code before the patient submits."""
    coupon, err = pricing.check_coupon(get_db(), request.args.get("code", ""))
    if err:
        return jsonify(ok=False, message=err)
    return jsonify(ok=True, code=coupon["code"].upper(), percent=coupon["discount_percent"],
                   message=f"{coupon['discount_percent']}% off applied.")


@bp.route("/book/<int:doctor_id>", methods=["GET", "POST"])
@login_required("patient")
def book(doctor_id):
    db = get_db()
    doc = db.execute("""SELECT d.id, u.name, s.name AS specialty, d.specialty_id, d.fee, d.bio, d.experience
                        FROM doctors d JOIN users u ON u.id=d.user_id
                        JOIN specialties s ON s.id=d.specialty_id WHERE d.id=?""", (doctor_id,)).fetchone()
    if not doc:
        abort(404)

    services = db.execute("""SELECT * FROM services WHERE specialty_id=? AND is_active=1
                             ORDER BY price, name""", (doc["specialty_id"],)).fetchall()

    d = request.values.get("date", "")
    slots = []
    if d:
        try:
            if datetime.strptime(d, "%Y-%m-%d").date() < date.today():
                flash("Choose today or a future date.", "danger")
                d = ""
            else:
                slots = free_slots(db, doctor_id, d)
        except ValueError:
            flash("That date isn't valid.", "danger")
            d = ""

    chosen_ids = set(request.form.getlist("service_ids")) if request.method == "POST" else set()
    coupon_code = request.form.get("coupon", "").strip() if request.method == "POST" else ""
    use_points = request.form.get("use_points") == "1"

    if request.method == "POST" and d:
        time = request.form.get("time", "")
        by_id = {str(s["id"]): s for s in services}
        errors = []
        if time not in slots:
            errors.append("That time was just taken or isn't available. Pick another time.")
        if not chosen_ids <= set(by_id):
            errors.append("One of the selected services isn't available for this doctor.")
        chosen = [by_id[i] for i in by_id if i in chosen_ids]   # keep the display order

        if not errors:
            try:
                db.execute("BEGIN IMMEDIATE")      # lock so coupon limits / points can't be over-used
                coupon = None
                if coupon_code:
                    coupon, err = pricing.check_coupon(db, coupon_code)
                    if err:
                        errors.append(err)
                balance = loyalty.balance(db, session["uid"]) if use_points else 0
                services_total = sum(s["price"] for s in chosen)
                q = pricing.quote(doc["fee"], services_total,
                                  coupon["discount_percent"] if coupon else 0, balance)
                if not errors:
                    cur = db.execute(
                        """INSERT INTO appointments(patient_id, doctor_id, date, time, visit_fee, services_total,
                               coupon_id, coupon_code, coupon_discount, points_used, points_discount, total_price)
                           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (session["uid"], doctor_id, d, time, doc["fee"], services_total,
                         coupon["id"] if coupon else None, coupon["code"].upper() if coupon else None,
                         q["coupon_discount"], q["points_used"], q["points_discount"], q["total"]))
                    for s in chosen:
                        db.execute("""INSERT INTO appointment_services(appointment_id, service_id, name, price)
                                      VALUES (?,?,?,?)""", (cur.lastrowid, s["id"], s["name"], s["price"]))
                    loyalty.redeem(db, session["uid"], cur.lastrowid, q["points_used"])
                    db.commit()
                    flash("Request sent. You'll see it here once the clinic approves it.", "success")
                    return redirect(url_for("patient.my_appointments"))
                db.rollback()
            except sqlite3.IntegrityError:
                db.rollback()
                errors.append("Someone just booked that time. Pick another one.")
                slots = free_slots(db, doctor_id, d)
        for e in errors:
            flash(e, "danger")

    return render_template("patient/book.html", doc=doc, date=d, slots=slots, services=services,
                           today=date.today().isoformat(),
                           chosen_time=request.form.get("time", ""),
                           chosen_ids=chosen_ids, coupon_code=coupon_code, use_points=use_points,
                           points=loyalty.balance(db, session["uid"]), point_value=POINT_VALUE_EGP)


APPT_SQL = f"""SELECT a.*, u.name AS doctor, sp.name AS specialty, {SERVICES_COLS}
               FROM appointments a
               JOIN doctors d ON d.id=a.doctor_id
               JOIN users u ON u.id=d.user_id
               JOIN specialties sp ON sp.id=d.specialty_id"""


@bp.route("/my-appointments")
@login_required("patient")
def my_appointments():
    rows = get_db().execute(APPT_SQL + " WHERE a.patient_id=? ORDER BY a.date DESC, a.time",
                            (session["uid"],)).fetchall()
    return render_template("patient/my_appointments.html", rows=rows)


@bp.route("/my-appointments/<int:aid>")
@login_required("patient")
def appointment_detail(aid):
    db = get_db()
    a = db.execute(APPT_SQL + " WHERE a.id=? AND a.patient_id=?", (aid, session["uid"])).fetchone()
    if not a:
        abort(404)
    return render_template("patient/appointment_detail.html", a=a, svcs=appointment_services(db, aid))


@bp.route("/cancel/<int:aid>", methods=["POST"])
@login_required("patient")
def cancel(aid):
    ok = workflow.cancel_by_patient(get_db(), aid, session["uid"])
    flash("Appointment cancelled." if ok else "That appointment can't be cancelled.", "info")
    return redirect(url_for("patient.my_appointments"))


@bp.route("/medical-history")
@login_required("patient")
def medical_history():
    records = get_db().execute("""
        SELECT a.id, a.date, a.time, a.diagnosis, a.prescription, a.notes,
               u.name AS doctor, sp.name AS specialty,
               (SELECT GROUP_CONCAT(x.name, ', ') FROM appointment_services x WHERE x.appointment_id=a.id) AS services_list
        FROM appointments a
        JOIN doctors d ON d.id=a.doctor_id JOIN users u ON u.id=d.user_id
        JOIN specialties sp ON sp.id=d.specialty_id
        WHERE a.patient_id=? AND a.status='completed'
        ORDER BY a.date DESC, a.time DESC""", (session["uid"],)).fetchall()
    return render_template("patient/medical_history.html", records=records)


# ---------------------------------------------------------------- notifications
@bp.route("/notifications")
@login_required("patient")
def notifications():
    db = get_db()
    events = db.execute("""SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 40""",
                        (session["uid"],)).fetchall()
    unread_ids = [e["id"] for e in events if not e["is_read"]]
    page = render_template("patient/notifications.html", events=events,
                           reminders=notify.reminders(db, session["uid"]),
                           upcoming=notify.upcoming(db, session["uid"]))
    if unread_ids:      # viewing the page marks everything as read (after highlighting it)
        db.execute("UPDATE notifications SET is_read=1 WHERE user_id=? AND is_read=0", (session["uid"],))
        db.commit()
    return page


# ---------------------------------------------------------------- loyalty points
@bp.route("/points")
@login_required("patient")
def points():
    db = get_db()
    ledger = db.execute("""SELECT l.*, a.date, a.time FROM points_ledger l
                           LEFT JOIN appointments a ON a.id=l.appointment_id
                           WHERE l.user_id=? ORDER BY l.id DESC LIMIT 50""", (session["uid"],)).fetchall()
    return render_template("patient/points.html", balance=loyalty.balance(db, session["uid"]), ledger=ledger,
                           per_visit=POINTS_PER_VISIT, point_value=POINT_VALUE_EGP, visit_minutes=VISIT_MINUTES)
