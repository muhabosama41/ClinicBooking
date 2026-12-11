"""Database connection, fresh setup and automatic upgrade of older databases."""
import sqlite3
from datetime import date, timedelta

from flask import g
from werkzeug.security import generate_password_hash

from config import DB_PATH, SCHEMA_PATH, VISIT_MINUTES
import sample_data

SCHEMA_VERSION = 3
ACTIVE = "('pending','accepted','confirmed')"


def _minutes(expr: str) -> str:
    return f"(CAST(substr({expr},1,2) AS INTEGER)*60 + CAST(substr({expr},4,2) AS INTEGER))"


def _overlap_sql(exclude_self: bool) -> str:
    skip = "a.id != NEW.id AND " if exclude_self else ""
    return f"""
    SELECT CASE WHEN EXISTS (
        SELECT 1 FROM appointments a
        WHERE {skip}a.doctor_id = NEW.doctor_id
          AND a.date = NEW.date
          AND a.status IN {ACTIVE}
          AND {_minutes('NEW.time')} < {_minutes('a.time')} + {VISIT_MINUTES}
          AND {_minutes('NEW.time')} + {VISIT_MINUTES} > {_minutes('a.time')}
    ) THEN RAISE(ABORT, 'Appointment overlaps an existing appointment') END;"""


TRIGGERS_SQL = f"""
CREATE TRIGGER IF NOT EXISTS prevent_appointment_overlap_insert
BEFORE INSERT ON appointments
WHEN NEW.status IN {ACTIVE}
BEGIN {_overlap_sql(False)} END;

CREATE TRIGGER IF NOT EXISTS prevent_appointment_overlap_update
BEFORE UPDATE OF doctor_id, date, time, status ON appointments
WHEN NEW.status IN {ACTIVE}
BEGIN {_overlap_sql(True)} END;
"""


def connect(path=DB_PATH) -> sqlite3.Connection:
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = connect()
    return g.db


def close_db(_exc=None):
    con = g.pop("db", None)
    if con is not None:
        con.close()


def _columns(con, table):
    return {r[1] for r in con.execute(f"PRAGMA table_info({table})")}


# ------------------------------------------------------------------ fresh DB
def create_fresh(path=DB_PATH, with_sample_appointments=True):
    """Create a brand-new database with schema + sample data."""
    if path.exists():
        path.unlink()
    con = connect(path)
    con.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    con.executescript(TRIGGERS_SQL)

    for name, email, pw, role in sample_data.USERS:
        con.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,?)",
                    (name, email, generate_password_hash(pw), role))
    for s in sample_data.SPECIALTIES:
        con.execute("INSERT INTO specialties(name) VALUES(?)", (s,))
    spec_id = {r["name"]: r["id"] for r in con.execute("SELECT * FROM specialties")}

    for email, (spec, bio, exp, fee) in sample_data.DOCTORS.items():
        uid = con.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()["id"]
        cur = con.execute(
            "INSERT INTO doctors(user_id,specialty_id,bio,experience,fee) VALUES(?,?,?,?,?)",
            (uid, spec_id[spec], bio, exp, fee))
        for day in ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"]:
            con.execute("INSERT INTO schedules(doctor_id,day,start_time,end_time) VALUES(?,?,?,?)",
                        (cur.lastrowid, day, "10:00", "14:00"))

    for name, desc, spec, price in sample_data.SERVICES:
        con.execute("INSERT INTO services(name,description,specialty_id,price) VALUES(?,?,?,?)",
                    (name, desc, spec_id[spec], price))

    con.execute("""INSERT INTO coupons(code, discount_percent, expires_on, max_uses)
                   VALUES('WELCOME20', 20, NULL, 50)""")

    if with_sample_appointments:
        t = date.today() + timedelta(days=1)
        while t.strftime("%A") not in ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"]:
            t += timedelta(days=1)
        ds = t.isoformat()
        mona = con.execute("SELECT id FROM users WHERE email='mona@patient.com'").fetchone()["id"]
        yous = con.execute("SELECT id FROM users WHERE email='youssef@patient.com'").fetchone()["id"]
        ecg = con.execute("SELECT id,name,price FROM services WHERE name='ECG'").fetchone()
        rows = [  # patient, doctor, time, status, fee, [services]
            (mona, 1, "10:00", "pending", 400, []),
            (yous, 1, "11:00", "accepted", 400, [ecg]),
            (mona, 2, "12:00", "pending", 300, []),
        ]
        for pid, did, tm, st, fee, svcs in rows:
            stotal = sum(x["price"] for x in svcs)
            cur = con.execute(
                """INSERT INTO appointments(patient_id,doctor_id,date,time,status,visit_fee,services_total,total_price)
                   VALUES(?,?,?,?,?,?,?,?)""", (pid, did, ds, tm, st, fee, stotal, fee + stotal))
            for x in svcs:
                con.execute("INSERT INTO appointment_services(appointment_id,service_id,name,price) VALUES(?,?,?,?)",
                            (cur.lastrowid, x["id"], x["name"], x["price"]))
    con.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
    con.commit()
    con.close()


# --------------------------------------------------------------- old DB upgrade
def upgrade_schema(path=DB_PATH):
    """Bring an older clinic.db up to date. Safe to run on every start."""
    if not path.exists():
        create_fresh(path)
        return
    con = connect(path)
    try:
        version = con.execute("PRAGMA user_version").fetchone()[0]

        # --- structure (idempotent)
        for col, ddl in {"phone": "TEXT", "experience": "INTEGER NOT NULL DEFAULT 0",
                         "fee": "REAL NOT NULL DEFAULT 0", "education": "TEXT"}.items():
            if col not in _columns(con, "doctors"):
                con.execute(f"ALTER TABLE doctors ADD COLUMN {col} {ddl}")
        legacy = {"visit_fee": "REAL NOT NULL DEFAULT 0", "service_price": "REAL"}
        for col, ddl in legacy.items():
            if col not in _columns(con, "appointments"):
                con.execute(f"ALTER TABLE appointments ADD COLUMN {col} {ddl}")

        # v3: multiple services, coupons, loyalty points, notifications
        con.executescript("""
            CREATE TABLE IF NOT EXISTS coupons(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              code TEXT NOT NULL UNIQUE COLLATE NOCASE,
              discount_percent INTEGER NOT NULL CHECK(discount_percent BETWEEN 1 AND 100),
              expires_on TEXT, max_uses INTEGER,
              is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
              created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')));
            CREATE TABLE IF NOT EXISTS appointment_services(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              appointment_id INTEGER NOT NULL REFERENCES appointments(id) ON DELETE CASCADE,
              service_id INTEGER REFERENCES services(id) ON DELETE SET NULL,
              name TEXT NOT NULL, price REAL NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS points_ledger(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
              appointment_id INTEGER REFERENCES appointments(id) ON DELETE SET NULL,
              points INTEGER NOT NULL,
              kind TEXT NOT NULL CHECK(kind IN('earn','redeem','refund')),
              note TEXT, created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')));
            CREATE TABLE IF NOT EXISTS notifications(
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
              kind TEXT NOT NULL, message TEXT NOT NULL,
              appointment_id INTEGER REFERENCES appointments(id) ON DELETE SET NULL,
              is_read INTEGER NOT NULL DEFAULT 0,
              created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')));
            CREATE INDEX IF NOT EXISTS idx_ledger_user ON points_ledger(user_id);
            CREATE INDEX IF NOT EXISTS idx_notif_user ON notifications(user_id, is_read);
            CREATE INDEX IF NOT EXISTS idx_appt_patient ON appointments(patient_id, date);
            CREATE INDEX IF NOT EXISTS idx_appt_services ON appointment_services(appointment_id);
        """)
        new_cols = {"services_total": "REAL NOT NULL DEFAULT 0",
                    "coupon_id": "INTEGER REFERENCES coupons(id) ON DELETE SET NULL",
                    "coupon_code": "TEXT",
                    "coupon_discount": "REAL NOT NULL DEFAULT 0",
                    "points_used": "INTEGER NOT NULL DEFAULT 0",
                    "points_discount": "REAL NOT NULL DEFAULT 0",
                    "total_price": "REAL NOT NULL DEFAULT 0"}
        for col, ddl in new_cols.items():
            if col not in _columns(con, "appointments"):
                con.execute(f"ALTER TABLE appointments ADD COLUMN {col} {ddl}")

        # Overlap triggers used per-service durations; the visit is now a fixed hour.
        con.execute("DROP TRIGGER IF EXISTS prevent_appointment_overlap_insert")
        con.execute("DROP TRIGGER IF EXISTS prevent_appointment_overlap_update")
        con.executescript(TRIGGERS_SQL)

        # --- one-time data changes
        if version < 2:
            spec_id = {r["name"]: r["id"] for r in con.execute("SELECT * FROM specialties")}
            for email, (_s, _b, exp, fee) in sample_data.DOCTORS.items():
                con.execute("""UPDATE doctors SET fee=? WHERE fee=0 AND user_id IN
                               (SELECT id FROM users WHERE email=?)""", (fee, email))
                con.execute("""UPDATE doctors SET experience=? WHERE experience=0 AND user_id IN
                               (SELECT id FROM users WHERE email=?)""", (exp, email))
            con.execute("UPDATE services SET is_active=0 WHERE name LIKE '%Consultation%'")
            for name, desc, spec, price in sample_data.SERVICES:
                if spec in spec_id:
                    con.execute("""INSERT INTO services(name,description,specialty_id,price)
                                   SELECT ?,?,?,? WHERE NOT EXISTS
                                   (SELECT 1 FROM services WHERE name = ? COLLATE NOCASE)""",
                                (name, desc, spec_id[spec], price, name))
            con.execute("""UPDATE appointments SET visit_fee =
                           (SELECT fee FROM doctors WHERE doctors.id = appointments.doctor_id)
                           WHERE visit_fee = 0""")
            con.execute("""UPDATE appointments SET service_price =
                           (SELECT price FROM services WHERE services.id = appointments.service_id)
                           WHERE service_id IS NOT NULL AND service_price IS NULL""")

        if version < 3:
            # Old bookings had at most one service (appointments.service_id): copy it to the
            # new appointment_services table and fill the price snapshot columns.
            if "service_id" in _columns(con, "appointments"):
                con.execute("""INSERT INTO appointment_services(appointment_id, service_id, name, price)
                               SELECT a.id, a.service_id, s.name, COALESCE(a.service_price, s.price)
                               FROM appointments a JOIN services s ON s.id = a.service_id
                               WHERE a.service_id IS NOT NULL
                                 AND NOT EXISTS (SELECT 1 FROM appointment_services x
                                                 WHERE x.appointment_id = a.id)""")
            con.execute("""UPDATE appointments SET
                             services_total = COALESCE((SELECT SUM(price) FROM appointment_services x
                                                        WHERE x.appointment_id = appointments.id), 0)""")
            con.execute("UPDATE appointments SET total_price = visit_fee + services_total")
            con.execute("""INSERT INTO coupons(code, discount_percent, expires_on, max_uses)
                           SELECT 'WELCOME20', 20, NULL, 50
                           WHERE NOT EXISTS (SELECT 1 FROM coupons WHERE code = 'WELCOME20')""")
        con.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        con.commit()
    finally:
        con.close()
