import sqlite3

from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from db import get_db

bp = Blueprint("auth", __name__)

HOME = {"admin": "admin.dashboard", "doctor": "doctor.dashboard", "patient": "patient.doctors"}


@bp.route("/")
def home():
    if "uid" not in session:
        return redirect(url_for("auth.login"))
    return redirect(url_for(HOME.get(session["role"], "auth.login")))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if "uid" in session:
        return redirect(url_for("auth.home"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = get_db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if user and check_password_hash(user["password"], request.form.get("password", "")):
            session.clear()
            session.update(uid=user["id"], name=user["name"], role=user["role"])
            return redirect(url_for("auth.home"))
        flash("That email and password don't match. Check them and try again.", "danger")
    return render_template("auth/login.html")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if "uid" in session:
        return redirect(url_for("auth.home"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or "@" not in email:
            flash("Enter your full name and a valid email address.", "danger")
        elif len(password) < 6:
            flash("Choose a password with at least 6 characters.", "danger")
        else:
            try:
                db = get_db()
                db.execute("INSERT INTO users(name,email,password,role) VALUES(?,?,?,'patient')",
                           (name, email, generate_password_hash(password)))
                db.commit()
                flash("Your account is ready. Sign in to book a visit.", "success")
                return redirect(url_for("auth.login"))
            except sqlite3.IntegrityError:
                flash("That email is already registered. Try signing in instead.", "danger")
    return render_template("auth/register.html")


@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))
