-- Clinic booking schema (fresh install). Triggers are created from db.py.
CREATE TABLE users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  email TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN('admin','doctor','patient'))
);

CREATE TABLE specialties(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT UNIQUE NOT NULL
);

-- doctors.fee is the price of the base visit (examination).
CREATE TABLE doctors(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  specialty_id INTEGER NOT NULL REFERENCES specialties(id),
  bio TEXT,
  phone TEXT,
  experience INTEGER NOT NULL DEFAULT 0,
  fee REAL NOT NULL DEFAULT 0,
  education TEXT
);

-- Working hours. Only the admin can change them.
CREATE TABLE schedules(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  doctor_id INTEGER NOT NULL REFERENCES doctors(id) ON DELETE CASCADE,
  day TEXT NOT NULL,
  start_time TEXT NOT NULL,
  end_time TEXT NOT NULL
);

-- Optional extras a patient can add to a visit. Priced separately, no extra time.
CREATE TABLE services(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE,
  description TEXT,
  specialty_id INTEGER NOT NULL REFERENCES specialties(id),
  duration_minutes INTEGER NOT NULL DEFAULT 30,   -- legacy, not used for scheduling
  price REAL NOT NULL DEFAULT 0,
  is_active INTEGER NOT NULL DEFAULT 1,
  CHECK(price >= 0),
  CHECK(is_active IN (0,1))
);

-- Discount codes created by the admin.
CREATE TABLE coupons(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE COLLATE NOCASE,
  discount_percent INTEGER NOT NULL CHECK(discount_percent BETWEEN 1 AND 100),
  expires_on TEXT,              -- last valid day (YYYY-MM-DD), NULL = never
  max_uses INTEGER,             -- NULL = unlimited
  is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- Prices are snapshots taken at booking time:
--   total_price = visit_fee + services_total - coupon_discount - points_discount
CREATE TABLE appointments(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  patient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  doctor_id INTEGER NOT NULL REFERENCES doctors(id) ON DELETE CASCADE,
  date TEXT NOT NULL,
  time TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK(status IN('pending','accepted','confirmed','rejected','cancelled','completed')),
  diagnosis TEXT,
  prescription TEXT,
  notes TEXT,
  visit_fee REAL NOT NULL DEFAULT 0,
  services_total REAL NOT NULL DEFAULT 0,
  coupon_id INTEGER REFERENCES coupons(id) ON DELETE SET NULL,
  coupon_code TEXT,
  coupon_discount REAL NOT NULL DEFAULT 0,
  points_used INTEGER NOT NULL DEFAULT 0,
  points_discount REAL NOT NULL DEFAULT 0,
  total_price REAL NOT NULL DEFAULT 0
);

-- A booking can include any number of services (or none).
CREATE TABLE appointment_services(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  appointment_id INTEGER NOT NULL REFERENCES appointments(id) ON DELETE CASCADE,
  service_id INTEGER REFERENCES services(id) ON DELETE SET NULL,
  name TEXT NOT NULL,
  price REAL NOT NULL DEFAULT 0
);

-- Loyalty points: balance = SUM(points).
CREATE TABLE points_ledger(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  appointment_id INTEGER REFERENCES appointments(id) ON DELETE SET NULL,
  points INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN('earn','redeem','refund')),
  note TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- In-site notifications (reminders are computed live, these are events).
CREATE TABLE notifications(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind TEXT NOT NULL,
  message TEXT NOT NULL,
  appointment_id INTEGER REFERENCES appointments(id) ON DELETE SET NULL,
  is_read INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE UNIQUE INDEX uq_slot ON appointments(doctor_id, date, time)
  WHERE status IN ('pending','accepted','confirmed');

CREATE INDEX idx_ledger_user ON points_ledger(user_id);
CREATE INDEX idx_notif_user ON notifications(user_id, is_read);
CREATE INDEX idx_appt_patient ON appointments(patient_id, date);
CREATE INDEX idx_appt_services ON appointment_services(appointment_id);
