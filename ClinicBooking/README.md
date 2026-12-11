# Clinic Booking System

Flask + SQLite. Hand-written CSS (no frameworks, no images, no external fonts).

## Run
- **Windows:** double-click `run.bat` (creates a virtual environment, installs Flask, starts the app)
- **Mac / Linux:** `./run.sh`
- Manual: `pip install -r requirements.txt` then `python app.py` (or `python backend/app.py`)

Open http://127.0.0.1:5000

## Project layout
```
ClinicBooking/
├── app.py                 shortcut: `python app.py` starts the real app in backend/
├── backend/               Python code
│   ├── app.py             app factory + entry point
│   ├── config.py          paths, visit length (60 min), loyalty-point rules
│   ├── db.py              connection, fresh setup, automatic upgrade of older databases
│   ├── scheduling.py      free-slot logic
│   ├── pricing.py         coupon validation + price calculation
│   ├── loyalty.py         loyalty points (earn / redeem / refund)
│   ├── notify.py          notifications + appointment reminders
│   ├── workflow.py        admin accept/reject, doctor complete, patient cancel
│   ├── chatbot.py         rule-based chatbot (questions, keywords, answers; English + Arabic)
│   ├── security.py        login guard + CSRF protection
│   ├── routes/            auth · patient · doctor · admin · chatbot
│   ├── database/          schema.sql · clinic.db (created automatically on first run)
│   ├── sample_data.py     sample users, doctors, services
│   └── init_db.py         reset the database with sample data
├── frontend/              everything the browser sees
│   ├── templates/         auth/ · patient/ · doctor/ · admin/ · _chatbot.html
│   └── static/            css/style.css · js/app.js · js/chatbot.js
├── archive/               old backups and previous versions (not used by the app)
├── requirements.txt
└── run.bat / run.sh
```

## Test accounts
| Role    | Email               | Password   |
|---------|---------------------|------------|
| Admin   | admin@clinic.com    | admin123   |
| Doctor  | ahmed@clinic.com    | doctor123  |
| Doctor  | sara@clinic.com     | doctor123  |
| Doctor  | omar@clinic.com     | doctor123  |
| Patient | mona@patient.com    | patient123 |
| Patient | youssef@patient.com | patient123 |

## How it works
- **Patient:** books a visit (60 minutes), optionally ticks **any number of services** (or none), can enter a **coupon** and/or use **loyalty points**, and sees the full breakdown under My appointments. Gets **notifications** (accepted / rejected / completed), a **reminder one day before** each visit, and a floating **chat assistant** (bottom-right) in English or Arabic.
- **Admin:** **accepts or rejects** every booking request (Overview or Appointments), manages each doctor's working hours and visit fee, services, and **coupons** (code, % off, expiry date, usage limit).
- **Doctor:** sees their appointments and weekly schedule (read-only) and **completes visits** that the admin accepted. Doctors no longer accept or reject bookings.
- **Prices:** total = visit fee + services - coupon - points. Prices are saved on the booking, so later price changes don't alter old bookings.
- **Loyalty points:** 20 points per completed visit, 1 point = 1 EGP off (change `POINTS_PER_VISIT` / `POINT_VALUE_EGP` in `backend/config.py`). Points used on a booking are returned if it is cancelled or rejected.
- **Coupons:** a code works only while it is active, not expired and not used up. Cancelled or rejected bookings don't count toward the usage limit. A sample code `WELCOME20` (20% off) is included.
- **Chatbot:** rule-based (predefined questions + keyword matching), answers come from live data in the database. Edit questions and answers in `backend/chatbot.py`.

## Upgrading
Your existing `backend/database/clinic.db` is upgraded automatically on start (bookings keep their prices; old single-service bookings are kept). If the file doesn't exist, a fresh sample database is created.

Reset to a clean sample database: `python backend/init_db.py`
