"""Clinic booking system - application entry point.

Run from the project root:   python backend/app.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, render_template, session  # noqa: E402

import config  # noqa: E402
import db  # noqa: E402
import loyalty  # noqa: E402
import notify  # noqa: E402
from security import check_csrf, csrf_token  # noqa: E402


def egp(value):
    """Format a price, e.g. 400 -> '400 EGP'."""
    if value is None:
        return "—"
    v = float(value)
    return f"{v:,.0f} EGP" if v == int(v) else f"{v:,.2f} EGP"


def time_range(start):
    """'10:00' -> '10:00 – 11:00' (the visit always lasts one hour)."""
    from scheduling import to_hhmm, to_min
    return f"{start} – {to_hhmm(to_min(start) + config.VISIT_MINUTES)}"


def pretty_date(value):
    from datetime import datetime
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%a, %d %b %Y")
    except (ValueError, TypeError):
        return value


def create_app():
    app = Flask(__name__, template_folder=str(config.TEMPLATE_DIR),
                static_folder=str(config.STATIC_DIR), static_url_path="/static")
    app.secret_key = config.load_secret_key()
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

    db.upgrade_schema()
    app.teardown_appcontext(db.close_db)
    app.before_request(check_csrf)

    app.jinja_env.filters.update(egp=egp, time_range=time_range, pretty_date=pretty_date)
    app.jinja_env.globals.update(csrf_token=csrf_token, VISIT_MINUTES=config.VISIT_MINUTES,
                                 WEEKDAYS=config.WEEKDAYS)

    @app.context_processor
    def patient_widgets():
        """Reminder banner, notification badge and points balance shown on every patient page."""
        if session.get("role") != "patient":
            return {}
        con = db.get_db()
        uid = session["uid"]
        reminders = notify.reminders(con, uid)
        return {"reminders": reminders, "points_balance": loyalty.balance(con, uid),
                "notif_count": notify.unread_count(con, uid) + len(reminders)}

    from routes.auth import bp as auth_bp
    from routes.chatbot import bp as chatbot_bp
    from routes.patient import bp as patient_bp
    from routes.doctor import bp as doctor_bp
    from routes.admin import bp as admin_bp
    for bp in (auth_bp, patient_bp, doctor_bp, admin_bp, chatbot_bp):
        app.register_blueprint(bp)

    @app.errorhandler(400)
    @app.errorhandler(404)
    def problem(e):
        return render_template("error.html", error=e), e.code

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=os.environ.get("FLASK_DEBUG", "1") == "1")
