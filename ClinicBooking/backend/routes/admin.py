import sqlite3
from datetime import datetime

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

import pricing
import workflow
from config import WEEKDAYS
from db import get_db
from queries import SERVICES_COLS, appointment_services
from security import login_required

bp = Blueprint("admin", __name__, url_prefix="/admin")


def _num(value, default=0.0, minimum=0.0):
    try:
        return max(minimum, float(value))
    except (TypeError, ValueError):
        return default


APPT_SQL = f"""SELECT a.*, p.name AS patient, du.name AS doctor, {SERVICES_COLS}
               FROM appointments a JOIN users p ON p.id=a.patient_id
               JOIN doctors d ON d.id=a.doctor_id JOIN users du ON du.id=d.user_id"""


# ------------------------------------------------------------------ overview
@bp.route("/")
@login_required("admin")
def dashboard():
    db = get_db()
    one = lambda sql: db.execute(sql).fetchone()[0]  # noqa: E731
    stats = {
        "doctors": one("SELECT COUNT(*) FROM doctors"),
        "patients": one("SELECT COUNT(*) FROM users WHERE role='patient'"),
        "pending": one("SELECT COUNT(*) FROM appointments WHERE status='pending'"),
        "today": one("SELECT COUNT(*) FROM appointments WHERE date=date('now','localtime') "
                     "AND status IN ('pending','accepted','confirmed','completed')"),
    }
    pending = db.execute(APPT_SQL + " WHERE a.status='pending' ORDER BY a.date, a.time").fetchall()
    recent = db.execute(APPT_SQL + " WHERE a.status!='pending' ORDER BY a.date DESC, a.time DESC LIMIT 8").fetchall()
    return render_template("admin/dashboard.html", stats=stats, pending=pending, recent=recent)


@bp.route("/appointment/<int:aid>/<decision>", methods=["POST"])
@login_required("admin")
def decide(aid, decision):
    """The admin (not the doctor) accepts or rejects booking requests."""
    if decision not in ("accepted", "rejected"):
        abort(404)
    if workflow.decide(get_db(), aid, decision):
        flash(f"Appointment {decision}. The patient was notified.", "success")
    else:
        flash("That appointment isn't waiting for a decision.", "info")
    back = request.form.get("next", "")
    return redirect(back if back.startswith("/admin") else url_for("admin.appointments"))


# ------------------------------------------------------------------- doctors
@bp.route("/doctors")
@login_required("admin")
def doctors():
    db = get_db()
    docs = db.execute("""SELECT d.id, u.name, u.email, s.name AS specialty, d.fee, d.experience,
                                (SELECT COUNT(*) FROM schedules sc WHERE sc.doctor_id=d.id) AS blocks
                         FROM doctors d JOIN users u ON u.id=d.user_id
                         JOIN specialties s ON s.id=d.specialty_id ORDER BY u.name""").fetchall()
    return render_template("admin/doctors.html", docs=docs,
                           specialties=db.execute("SELECT * FROM specialties ORDER BY name").fetchall())


@bp.route("/doctor", methods=["POST"])
@login_required("admin")
def add_doctor():
    f, db = request.form, get_db()
    if len(f.get("password", "")) < 6:
        flash("Give the doctor a password with at least 6 characters.", "danger")
        return redirect(url_for("admin.doctors"))
    try:
        cur = db.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,'doctor')",
                         (f["name"].strip(), f["email"].strip().lower(), generate_password_hash(f["password"])))
        db.execute("""INSERT INTO doctors(user_id,specialty_id,bio,phone,experience,fee,education)
                      VALUES(?,?,?,?,?,?,?)""",
                   (cur.lastrowid, f["specialty_id"], f.get("bio", "").strip(), f.get("phone", "").strip(),
                    int(_num(f.get("experience"))), _num(f.get("fee")), f.get("education", "").strip()))
        db.commit()
        did = db.execute("SELECT id FROM doctors WHERE user_id=?", (cur.lastrowid,)).fetchone()["id"]
        flash("Doctor added. Now set their working hours.", "success")
        return redirect(url_for("admin.edit_doctor", did=did))
    except sqlite3.IntegrityError:
        db.rollback()
        flash("That email is already in use.", "danger")
    return redirect(url_for("admin.doctors"))


def _doctor_or_404(db, did):
    doc = db.execute("""SELECT d.*, u.name, u.email FROM doctors d JOIN users u ON u.id=d.user_id
                        WHERE d.id=?""", (did,)).fetchone()
    if not doc:
        abort(404)
    return doc


@bp.route("/doctor/<int:did>", methods=["GET", "POST"])
@login_required("admin")
def edit_doctor(did):
    db = get_db()
    doc = _doctor_or_404(db, did)
    if request.method == "POST":
        f = request.form
        try:
            db.execute("UPDATE users SET name=?, email=? WHERE id=?",
                       (f["name"].strip(), f["email"].strip().lower(), doc["user_id"]))
            if f.get("password"):
                if len(f["password"]) < 6:
                    raise ValueError("short")
                db.execute("UPDATE users SET password=? WHERE id=?",
                           (generate_password_hash(f["password"]), doc["user_id"]))
            db.execute("""UPDATE doctors SET specialty_id=?, bio=?, phone=?, experience=?, fee=?, education=?
                          WHERE id=?""",
                       (f["specialty_id"], f.get("bio", "").strip(), f.get("phone", "").strip(),
                        int(_num(f.get("experience"))), _num(f.get("fee")), f.get("education", "").strip(), did))
            db.commit()
            flash("Doctor details saved.", "success")
        except ValueError:
            db.rollback()
            flash("A new password needs at least 6 characters.", "danger")
        except sqlite3.IntegrityError:
            db.rollback()
            flash("That email is already in use.", "danger")
        return redirect(url_for("admin.edit_doctor", did=did))
    blocks = db.execute("SELECT * FROM schedules WHERE doctor_id=?", (did,)).fetchall()
    blocks = sorted(blocks, key=lambda b: (WEEKDAYS.index(b["day"]) if b["day"] in WEEKDAYS else 9, b["start_time"]))
    return render_template("admin/doctor_edit.html", doc=doc, blocks=blocks,
                           specialties=db.execute("SELECT * FROM specialties ORDER BY name").fetchall())


@bp.route("/doctor/delete/<int:did>", methods=["POST"])
@login_required("admin")
def delete_doctor(did):
    db = get_db()
    r = db.execute("SELECT user_id FROM doctors WHERE id=?", (did,)).fetchone()
    if r:
        db.execute("DELETE FROM users WHERE id=?", (r["user_id"],))
        db.commit()
        flash("Doctor removed.", "info")
    return redirect(url_for("admin.doctors"))


# ----------------------------------------------------------------- schedules
def _valid_block(db, did, day, start, end, skip_id=None):
    if day not in WEEKDAYS or not start or not end:
        return "Choose a day, a start time and an end time."
    if start >= end:
        return "The start time must be before the end time."
    for b in db.execute("SELECT * FROM schedules WHERE doctor_id=? AND day=?", (did, day)):
        if b["id"] != skip_id and start < b["end_time"] and end > b["start_time"]:
            return f"That overlaps the existing {day} block ({b['start_time']}–{b['end_time']})."
    return None


@bp.route("/doctor/<int:did>/schedule", methods=["POST"])
@login_required("admin")
def add_schedule(did):
    db = get_db()
    _doctor_or_404(db, did)
    f = request.form
    err = _valid_block(db, did, f.get("day"), f.get("start_time"), f.get("end_time"))
    if err:
        flash(err, "danger")
    else:
        db.execute("INSERT INTO schedules(doctor_id,day,start_time,end_time) VALUES(?,?,?,?)",
                   (did, f["day"], f["start_time"], f["end_time"]))
        db.commit()
        flash("Working hours added.", "success")
    return redirect(url_for("admin.edit_doctor", did=did) + "#schedule")


@bp.route("/doctor/<int:did>/schedule/<int:sid>", methods=["POST"])
@login_required("admin")
def update_schedule(did, sid):
    db = get_db()
    f = request.form
    if not db.execute("SELECT 1 FROM schedules WHERE id=? AND doctor_id=?", (sid, did)).fetchone():
        abort(404)
    err = _valid_block(db, did, f.get("day"), f.get("start_time"), f.get("end_time"), skip_id=sid)
    if err:
        flash(err, "danger")
    else:
        db.execute("UPDATE schedules SET day=?, start_time=?, end_time=? WHERE id=? AND doctor_id=?",
                   (f["day"], f["start_time"], f["end_time"], sid, did))
        db.commit()
        flash("Working hours updated.", "success")
    return redirect(url_for("admin.edit_doctor", did=did) + "#schedule")


@bp.route("/doctor/<int:did>/schedule/<int:sid>/delete", methods=["POST"])
@login_required("admin")
def delete_schedule(did, sid):
    db = get_db()
    db.execute("DELETE FROM schedules WHERE id=? AND doctor_id=?", (sid, did))
    db.commit()
    flash("Working hours removed.", "info")
    return redirect(url_for("admin.edit_doctor", did=did) + "#schedule")


# ------------------------------------------------------------------ services
@bp.route("/services")
@login_required("admin")
def services():
    db = get_db()
    rows = db.execute("""SELECT sv.*, sp.name AS specialty FROM services sv
                         JOIN specialties sp ON sp.id=sv.specialty_id
                         ORDER BY sp.name, sv.is_active DESC, sv.name""").fetchall()
    return render_template("admin/services.html", rows=rows,
                           specialties=db.execute("SELECT * FROM specialties ORDER BY name").fetchall())


@bp.route("/service", methods=["POST"])
@login_required("admin")
def add_service():
    f, db = request.form, get_db()
    try:
        db.execute("INSERT INTO services(name,description,specialty_id,price) VALUES(?,?,?,?)",
                   (f["name"].strip(), f.get("description", "").strip(), f["specialty_id"], _num(f.get("price"))))
        db.commit()
        flash("Service added.", "success")
    except sqlite3.IntegrityError:
        db.rollback()
        flash("A service with that name already exists.", "danger")
    return redirect(url_for("admin.services"))


@bp.route("/service/<int:sid>", methods=["POST"])
@login_required("admin")
def edit_service(sid):
    f, db = request.form, get_db()
    try:
        db.execute("UPDATE services SET name=?, description=?, specialty_id=?, price=?, is_active=? WHERE id=?",
                   (f["name"].strip(), f.get("description", "").strip(), f["specialty_id"],
                    _num(f.get("price")), 1 if f.get("is_active") else 0, sid))
        db.commit()
        flash("Service saved.", "success")
    except sqlite3.IntegrityError:
        db.rollback()
        flash("A service with that name already exists.", "danger")
    return redirect(url_for("admin.services"))


@bp.route("/specialty", methods=["POST"])
@login_required("admin")
def add_specialty():
    db = get_db()
    try:
        db.execute("INSERT INTO specialties(name) VALUES(?)", (request.form["name"].strip(),))
        db.commit()
        flash("Specialty added.", "success")
    except sqlite3.IntegrityError:
        flash("That specialty already exists.", "danger")
    return redirect(request.referrer or url_for("admin.doctors"))


# -------------------------------------------------------------- appointments
@bp.route("/appointments")
@login_required("admin")
def appointments():
    flt = request.args.get("status", "")
    sql, args = APPT_SQL, []
    if flt in ("pending", "accepted", "completed", "cancelled", "rejected"):
        sql += " WHERE a.status=?"
        args.append(flt)
    rows = get_db().execute(sql + " ORDER BY a.date DESC, a.time DESC", args).fetchall()
    return render_template("admin/appointments.html", rows=rows, flt=flt)


@bp.route("/appointment/<int:aid>")
@login_required("admin")
def appointment_details(aid):
    db = get_db()
    a = db.execute(f"""SELECT a.*, p.name AS patient, p.email AS patient_email, du.name AS doctor,
                              sp.name AS specialty, {SERVICES_COLS}
                       FROM appointments a JOIN users p ON p.id=a.patient_id
                       JOIN doctors d ON d.id=a.doctor_id JOIN users du ON du.id=d.user_id
                       JOIN specialties sp ON sp.id=d.specialty_id WHERE a.id=?""", (aid,)).fetchone()
    if not a:
        abort(404)
    return render_template("admin/appointment_details.html", a=a, svcs=appointment_services(db, aid))


# ------------------------------------------------------------------- coupons
def _clean_coupon_form(f):
    """Return (percent, expires_on, max_uses, error)."""
    try:
        percent = int(f.get("discount_percent", ""))
    except ValueError:
        return None, None, None, "Enter the discount as a whole number between 1 and 100."
    if not 1 <= percent <= 100:
        return None, None, None, "The discount must be between 1% and 100%."
    expires = f.get("expires_on", "").strip() or None
    if expires:
        try:
            datetime.strptime(expires, "%Y-%m-%d")
        except ValueError:
            return None, None, None, "The expiry date isn't valid."
    max_uses = f.get("max_uses", "").strip()
    if max_uses:
        if not max_uses.isdigit() or int(max_uses) < 1:
            return None, None, None, "Usage limit must be a whole number of 1 or more (or leave it empty)."
        max_uses = int(max_uses)
    else:
        max_uses = None
    return percent, expires, max_uses, None


@bp.route("/coupons")
@login_required("admin")
def coupons():
    db = get_db()
    rows = []
    for c in db.execute("SELECT * FROM coupons ORDER BY id DESC"):
        rows.append(dict(c, used=pricing.used_count(db, c["id"]), status=pricing.coupon_status(db, c)))
    return render_template("admin/coupons.html", rows=rows)


@bp.route("/coupon", methods=["POST"])
@login_required("admin")
def add_coupon():
    f, db = request.form, get_db()
    code = f.get("code", "").strip().upper().replace(" ", "")
    percent, expires, max_uses, err = _clean_coupon_form(f)
    if not code or not code.isalnum():
        err = "Use letters and numbers only for the code, for example WELCOME20."
    if err:
        flash(err, "danger")
    else:
        try:
            db.execute("INSERT INTO coupons(code,discount_percent,expires_on,max_uses) VALUES(?,?,?,?)",
                       (code, percent, expires, max_uses))
            db.commit()
            flash(f"Coupon {code} created.", "success")
        except sqlite3.IntegrityError:
            db.rollback()
            flash("A coupon with that code already exists.", "danger")
    return redirect(url_for("admin.coupons"))


@bp.route("/coupon/<int:cid>", methods=["POST"])
@login_required("admin")
def edit_coupon(cid):
    f, db = request.form, get_db()
    percent, expires, max_uses, err = _clean_coupon_form(f)
    if err:
        flash(err, "danger")
    else:
        db.execute("""UPDATE coupons SET discount_percent=?, expires_on=?, max_uses=?, is_active=? WHERE id=?""",
                   (percent, expires, max_uses, 1 if f.get("is_active") else 0, cid))
        db.commit()
        flash("Coupon saved.", "success")
    return redirect(url_for("admin.coupons"))
