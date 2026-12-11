"""Login guard + CSRF protection."""
import secrets
from functools import wraps

from flask import abort, flash, redirect, request, session, url_for


def login_required(role=None):
    def deco(f):
        @wraps(f)
        def wrap(*a, **k):
            if "uid" not in session:
                return redirect(url_for("auth.login"))
            if role and session.get("role") != role:
                flash("You don't have access to that page.", "danger")
                return redirect(url_for("auth.home"))
            return f(*a, **k)
        return wrap
    return deco


def csrf_token() -> str:
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


def check_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
        good = session.get("_csrf", "")
        if not good or not secrets.compare_digest(sent, good):
            abort(400, "Your session expired. Go back, refresh the page and try again.")
