import sqlite3, os
from datetime import datetime, date, timedelta
from functools import wraps
from flask import Flask, g, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "change-this-secret"
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clinic.db")

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB); g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db

@app.teardown_appcontext
def close_db(e=None):
    d = g.pop("db", None)
    if d: d.close()

def login_required(role=None):
    def deco(f):
        @wraps(f)
        def wrap(*a, **k):
            if "uid" not in session: return redirect(url_for("login"))
            if role and session["role"] != role:
                flash("Not allowed.", "danger"); return redirect(url_for("home"))
            return f(*a, **k)
        return wrap
    return deco

def my_doctor_id():
    r = db().execute("SELECT id FROM doctors WHERE user_id=?", (session["uid"],)).fetchone()
    return r["id"] if r else None

def free_slots(doctor_id, d, duration_minutes=60, exclude_appointment_id=None):
    day = datetime.strptime(d, "%Y-%m-%d").strftime("%A")

    schedules = db().execute("""
        SELECT start_time, end_time
        FROM schedules
        WHERE doctor_id = ? AND day = ?
    """, (doctor_id, day)).fetchall()

    appointments = db().execute("""
        SELECT
            a.time,
            COALESCE(s.duration_minutes, 60) AS duration
        FROM appointments a
        LEFT JOIN services s ON s.id = a.service_id
        WHERE a.doctor_id = ?
          AND a.date = ?
          AND a.status IN ('pending', 'accepted', 'confirmed')
          AND (? IS NULL OR a.id != ?)
    """, (doctor_id, d, exclude_appointment_id, exclude_appointment_id)).fetchall()

    # Convert existing appointments into time intervals
    booked_intervals = []

    for appointment in appointments:
        start = datetime.strptime(
            appointment["time"], "%H:%M"
        )

        start_minutes = start.hour * 60 + start.minute
        end_minutes = start_minutes + appointment["duration"]

        booked_intervals.append((start_minutes, end_minutes))

    slots = []

    for schedule in schedules:
        start = datetime.strptime(
            schedule["start_time"], "%H:%M"
        )
        end = datetime.strptime(
            schedule["end_time"], "%H:%M"
        )

        current_minutes = start.hour * 60 + start.minute
        schedule_end = end.hour * 60 + end.minute

        while current_minutes + duration_minutes <= schedule_end:

            candidate_end = current_minutes + duration_minutes

            # Check whether the candidate overlaps an existing appointment
            overlapping = any(
                current_minutes < booked_end
                and candidate_end > booked_start
                for booked_start, booked_end in booked_intervals
            )

            if not overlapping:
                hour = current_minutes // 60
                minute = current_minutes % 60
                slots.append(f"{hour:02d}:{minute:02d}")

            # Keep the existing one-hour slot interval
            current_minutes += 60

    return slots

@app.route("/")
def home():
    if "uid" not in session: return redirect(url_for("login"))
    return redirect(url_for({"admin": "admin_dashboard", "doctor": "doctor_dashboard"}.get(session["role"], "doctors")))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = db().execute("SELECT * FROM users WHERE email=?", (request.form["email"].strip().lower(),)).fetchone()
        if u and check_password_hash(u["password"], request.form["password"]):
            session.update(uid=u["id"], name=u["name"], role=u["role"]); return redirect(url_for("home"))
        flash("Wrong email or password.", "danger")
    return render_template("login.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        try:
            db().execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,'patient')",
                (request.form["name"].strip(), request.form["email"].strip().lower(), generate_password_hash(request.form["password"])))
            db().commit(); flash("Account created. Please log in.", "success"); return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("Email already registered.", "danger")
    return render_template("register.html")

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("login"))

# ---------------- Patient ----------------
@app.route("/doctors")
@login_required("patient")
def doctors():
    sp = request.args.get("specialty", "")
    q = """SELECT d.id,u.name,s.name AS specialty,d.bio FROM doctors d JOIN users u ON u.id=d.user_id
           JOIN specialties s ON s.id=d.specialty_id"""
    rows = db().execute(q + (" WHERE s.id=?" if sp else ""), (sp,) if sp else ()).fetchall()
    return render_template("doctors.html", doctors=rows, specialties=db().execute("SELECT * FROM specialties").fetchall(), sp=sp)

@app.route("/book/<int:doctor_id>", methods=["GET", "POST"])
@login_required("patient")
def book(doctor_id):

    doc = db().execute("""
        SELECT d.id, u.name, s.name AS specialty, d.specialty_id
        FROM doctors d
        JOIN users u ON u.id = d.user_id
        JOIN specialties s ON s.id = d.specialty_id
        WHERE d.id = ?
    """, (doctor_id,)).fetchone()

    if not doc:
        return redirect(url_for("doctors"))

    # Get active services related to doctor's specialty
    services = db().execute("""
        SELECT *
        FROM services
        WHERE specialty_id = ?
        AND is_active = 1
        ORDER BY name
    """, (doc["specialty_id"],)).fetchall()

    d = request.values.get("date", "")
    selected_service_id = request.values.get("service_id", "")
    selected_service = None
    slots = []

    if d:
        try:
            selected_date = datetime.strptime(d, "%Y-%m-%d").date()

            if selected_date < date.today():
                flash("Choose a future date.", "danger")
                d = ""
            else:
                selected_service_id = request.values.get("service_id", "")

                selected_service = db().execute("""
                    SELECT duration_minutes
                    FROM services
                    WHERE id = ?
                    AND specialty_id = ?
                    AND is_active = 1
                """, (selected_service_id, doc["specialty_id"])).fetchone()

                if selected_service:
                    slots = free_slots(
                        doctor_id,
                        d,
                        selected_service["duration_minutes"]
                    )

        except ValueError:
            flash("Invalid date.", "danger")
            d = ""

    if request.method == "POST":

        service_id = request.form.get("service_id", "")
        selected_time = request.form.get("time", "")

        service = db().execute("""
            SELECT id, price, duration_minutes
            FROM services
            WHERE id = ?
            AND specialty_id = ?
            AND is_active = 1
        """, (service_id, doc["specialty_id"])).fetchone()

        if not service:
            flash("Please select a valid service.", "danger")

        elif selected_time not in slots:
            flash("Selected time is not available.", "danger")

        else:
            try:
                db().execute("""
                    INSERT INTO appointments
                    (patient_id, doctor_id, date, time, service_id)
                    VALUES (?, ?, ?, ?, ?)
                """, (
                    session["uid"],
                    doctor_id,
                    d,
                    selected_time,
                    service["id"]
                ))

                db().commit()

                flash("Appointment requested successfully!", "success")

                return redirect(url_for("my_appointments"))

            except sqlite3.IntegrityError:
                db().rollback()
                flash("Someone just booked this slot.", "danger")

    return render_template(
        "book.html",
        doc=doc,
        date=d,
        slots=slots,
        services=services,
        selected_service=selected_service,
        selected_service_id=selected_service_id,
        today=date.today().isoformat()
    )

@app.route("/my-appointments")
@login_required("patient")
def my_appointments():
    rows = db().execute("""
        SELECT a.*,
               u.name AS doctor,
               s.name AS service_name,
               s.price AS service_price,
               s.duration_minutes AS service_duration
        FROM appointments a
        JOIN doctors d ON d.id = a.doctor_id
        JOIN users u ON u.id = d.user_id
        LEFT JOIN services s ON s.id = a.service_id
        WHERE a.patient_id = ?
        ORDER BY a.date DESC, a.time
    """, (session["uid"],)).fetchall()

    return render_template("my_appointments.html", rows=rows)

@app.route("/cancel/<int:aid>", methods=["POST"])
@login_required("patient")
def cancel(aid):
    db().execute("UPDATE appointments SET status='cancelled' WHERE id=? AND patient_id=? AND status IN('pending','accepted')", (aid, session["uid"]))
    db().commit(); flash("Appointment cancelled.", "info"); return redirect(url_for("my_appointments"))

# ---------------- Doctor ----------------
@app.route("/doctor")
@login_required("doctor")
def doctor_dashboard():
    did = my_doctor_id()
    rows = db().execute("""
        SELECT a.*,
               u.name AS patient,
               s.name AS service_name,
               s.price AS service_price,
               s.duration_minutes AS service_duration
        FROM appointments a
        JOIN users u ON u.id = a.patient_id
        LEFT JOIN services s ON s.id = a.service_id
        WHERE a.doctor_id = ?
        ORDER BY a.date, a.time
    """, (did,)).fetchall()
    sch = db().execute("SELECT * FROM schedules WHERE doctor_id=?", (did,)).fetchall()
    return render_template("doctor.html", rows=rows, sch=sch)

@app.route("/doctor/status/<int:aid>/<status>", methods=["POST"])
@login_required("doctor")
def set_status(aid, status):
    if status in ("accepted", "rejected"):
        db().execute("UPDATE appointments SET status=? WHERE id=? AND doctor_id=?", (status, aid, my_doctor_id())); db().commit()
    return redirect(url_for("doctor_dashboard"))

# ---------------- Medical Records ----------------

@app.route("/doctor/complete-visit/<int:aid>", methods=["GET", "POST"])
@login_required("doctor")
def complete_visit(aid):

    appointment = db().execute("""
        SELECT
            a.*,
            p.name AS patient,
            p.email AS patient_email,
            d.id AS doctor_id
        FROM appointments a
        JOIN users p ON p.id = a.patient_id
        JOIN doctors d ON d.id = a.doctor_id
        WHERE a.id = ?
        AND d.user_id = ?
    """, (aid, session["uid"])).fetchone()

    if not appointment:
        flash("Appointment not found.", "danger")
        return redirect(url_for("doctor_dashboard"))

    if appointment["status"] == "completed":
        flash("This visit is already completed.", "info")
        return redirect(url_for("doctor_dashboard"))

    if appointment["status"] != "accepted":
        flash("Only accepted appointments can be completed.", "danger")
        return redirect(url_for("doctor_dashboard"))

    if request.method == "POST":

        diagnosis = request.form.get("diagnosis", "").strip()
        prescription = request.form.get("prescription", "").strip()
        notes = request.form.get("notes", "").strip()

        if not diagnosis:
            flash("Diagnosis is required.", "danger")

        else:
            result = db().execute("""
                UPDATE appointments
                SET diagnosis = ?,
                    prescription = ?,
                    notes = ?,
                    status = 'completed'
                WHERE id = ?
                AND doctor_id = ?
                AND status = 'accepted'
            """, (
                diagnosis,
                prescription,
                notes,
                aid,
                appointment["doctor_id"]
            ))

            db().commit()

            if result.rowcount:
                flash("Visit completed successfully.", "success")
            else:
                flash("Appointment could not be completed.", "danger")

            return redirect(url_for("doctor_dashboard"))

    return render_template(
        "complete_visit.html",
        appointment=appointment
    )


@app.route("/medical-history")
@login_required("patient")
def medical_history():

    records = db().execute("""
        SELECT
            a.id,
            a.date,
            a.time,
            a.diagnosis,
            a.prescription,
            a.notes,
            d.name AS doctor,
            s.name AS specialty
        FROM appointments a
        JOIN doctors doc ON doc.id = a.doctor_id
        JOIN users d ON d.id = doc.user_id
        JOIN specialties s ON s.id = doc.specialty_id
        WHERE a.patient_id = ?
        AND a.status = 'completed'
        ORDER BY a.date DESC, a.time DESC
    """, (session["uid"],)).fetchall()

    return render_template(
        "medical_history.html",
        records=records
    )

@app.route("/doctor/schedule", methods=["POST"])
@login_required("doctor")
def add_schedule():
    f = request.form
    if f["start_time"] < f["end_time"]:
        db().execute("INSERT INTO schedules(doctor_id,day,start_time,end_time) VALUES(?,?,?,?)", (my_doctor_id(), f["day"], f["start_time"], f["end_time"])); db().commit()
    else: flash("Start must be before end.", "danger")
    return redirect(url_for("doctor_dashboard"))

@app.route("/doctor/schedule/delete/<int:sid>", methods=["POST"])
@login_required("doctor")
def del_schedule(sid):
    db().execute("DELETE FROM schedules WHERE id=? AND doctor_id=?", (sid, my_doctor_id())); db().commit()
    return redirect(url_for("doctor_dashboard"))

# ---------------- Admin ----------------
@app.route("/admin")
@login_required("admin")
def admin_dashboard():
    docs = db().execute("""SELECT d.id,u.name,u.email,s.name AS specialty FROM doctors d JOIN users u ON u.id=d.user_id
        JOIN specialties s ON s.id=d.specialty_id""").fetchall()
    apps = db().execute("""SELECT a.*,p.name AS patient,du.name AS doctor FROM appointments a JOIN users p ON p.id=a.patient_id
        JOIN doctors d ON d.id=a.doctor_id JOIN users du ON du.id=d.user_id ORDER BY a.date DESC,a.time""").fetchall()
    return render_template("admin.html", docs=docs, apps=apps, specialties=db().execute("SELECT * FROM specialties").fetchall())

@app.route("/admin/specialty", methods=["POST"])
@login_required("admin")
def add_specialty():
    try: db().execute("INSERT INTO specialties(name) VALUES(?)", (request.form["name"].strip(),)); db().commit()
    except sqlite3.IntegrityError: flash("Specialty exists.", "danger")
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/doctor", methods=["POST"])
@login_required("admin")
def add_doctor():
    f = request.form
    try:
        cur = db().execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,'doctor')",
                           (f["name"].strip(), f["email"].strip().lower(), generate_password_hash(f["password"])))
        db().execute("INSERT INTO doctors(user_id,specialty_id,bio) VALUES(?,?,?)", (cur.lastrowid, f["specialty_id"], f["bio"]))
        db().commit(); flash("Doctor added.", "success")
    except sqlite3.IntegrityError: flash("Email already used.", "danger")
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/doctor/delete/<int:did>", methods=["POST"])
@login_required("admin")
def delete_doctor(did):
    r = db().execute("SELECT user_id FROM doctors WHERE id=?", (did,)).fetchone()
    if r: db().execute("DELETE FROM users WHERE id=?", (r["user_id"],)); db().commit()
    return redirect(url_for("admin_dashboard"))
# ---------------- Appointment Details ----------------

@app.route("/admin/appointment/<int:aid>")
@login_required("admin")
def appointment_details(aid):

    appointment = db().execute("""
        SELECT
            a.*,
            p.name AS patient,
            p.email AS patient_email,
            du.name AS doctor,
            s.name AS specialty,
            sv.name AS service,
            sv.price AS price,
            sv.duration_minutes AS duration
        FROM appointments a
        JOIN users p ON p.id = a.patient_id
        JOIN doctors d ON d.id = a.doctor_id
        JOIN users du ON du.id = d.user_id
        JOIN specialties s ON s.id = d.specialty_id
        LEFT JOIN services sv ON sv.id = a.service_id
        WHERE a.id = ?
    """, (aid,)).fetchone()

    if not appointment:
        flash("Appointment not found.", "danger")
        return redirect(url_for("admin_dashboard"))

    return render_template(
        "appointment_details.html",
        appointment=appointment
    )
if __name__ == "__main__":
    app.run(debug=True)
