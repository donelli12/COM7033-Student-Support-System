from datetime import datetime, timedelta, timezone

from flask import Blueprint, current_app, g, jsonify, make_response

from audit import log_event
from database import get_db, utcnow
from security import (EMAIL_RE, PASSWORD_RULES, burn_password_check, clean_text, clear_session_cookie,
                      client_ip, create_session, destroy_current_session, destroy_user_sessions,
                      hash_password, json_body, login_limiter, login_required, password_problems,
                      set_session_cookie, verify_password)

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

GENERIC_LOGIN_ERROR = "Invalid email or password."


def public_user(u):
    return {
        "id": u["id"], "email": u["email"], "full_name": u["full_name"], "role": u["role"],
        "student_number": u["student_number"], "course": u["course"],
    }


@bp.post("/register")
def register():
    data = json_body()
    errors = {}
    full_name = clean_text(data.get("full_name"), "full_name", 2, 100, errors)
    email = clean_text(data.get("email"), "email", 5, 254, errors)
    student_number = clean_text(data.get("student_number"), "student_number", 4, 20, errors)
    course = clean_text(data.get("course"), "course", 2, 120, errors)
    password = data.get("password") if isinstance(data.get("password"), str) else ""

    if email and not EMAIL_RE.match(email):
        errors["email"] = "Enter a valid email address."
    domain = current_app.config["ALLOWED_EMAIL_DOMAIN"]
    if email and domain and not email.lower().endswith("@" + domain.lower()):
        errors["email"] = f"Use your university email address (@{domain})."
    if student_number and not student_number.isalnum():
        errors["student_number"] = "Student ID must be letters and numbers only."
    problems = password_problems(password, email or "")
    if problems:
        errors["password"] = " ".join(problems)
    if errors:
        return jsonify(error="Please correct the highlighted fields.", fields=errors), 400

    db = get_db()
    exists = db.execute("SELECT 1 FROM users WHERE email = ? OR student_number = ?",
                        (email, student_number)).fetchone()
    if exists:
        log_event("REGISTER", "user", None, outcome="failure", details={"reason": "duplicate"})
        db.commit()
        return jsonify(error="An account with these details already exists. Try signing in."), 409

    now = utcnow()
    cur = db.execute(
        "INSERT INTO users (email, password_hash, full_name, role, student_number, course, created_at, "
        "password_changed_at) VALUES (?, ?, ?, 'student', ?, ?, ?, ?)",
        (email.lower(), hash_password(password), full_name, student_number.upper(), course, now, now),
    )
    user = db.execute("SELECT * FROM users WHERE id = ?", (cur.lastrowid,)).fetchone()
    log_event("REGISTER", "user", user["id"], user=user)
    db.commit()
    return jsonify(message="Account created. You can now sign in."), 201


@bp.post("/login")
def login():
    if not login_limiter.allow(client_ip(), current_app.config["LOGIN_RATE_LIMIT"],
                               current_app.config["LOGIN_RATE_WINDOW_SECONDS"]):
        log_event("LOGIN", "user", None, outcome="denied", details={"reason": "rate_limited"})
        get_db().commit()
        return jsonify(error="Too many sign-in attempts. Please wait a few minutes and try again."), 429

    data = json_body()
    email = (data.get("email") or "").strip().lower() if isinstance(data.get("email"), str) else ""
    password = data.get("password") if isinstance(data.get("password"), str) else ""
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()

    if not user:
        burn_password_check(password)
        log_event("LOGIN", "user", None, outcome="failure", details={"reason": "unknown_account"})
        db.commit()
        return jsonify(error=GENERIC_LOGIN_ERROR), 401

    now = datetime.now(timezone.utc)
    if user["locked_until"] and datetime.fromisoformat(user["locked_until"]) > now:
        burn_password_check(password)
        log_event("LOGIN", "user", user["id"], outcome="denied", details={"reason": "locked"}, user=user)
        db.commit()
        return jsonify(error="This account is temporarily locked after repeated failed sign-ins. "
                             "Try again later or contact the Student Support Service."), 423

    if not verify_password(user["password_hash"], password) or not user["is_active"]:
        attempts = user["failed_attempts"] + 1
        locked_until = None
        if attempts >= current_app.config["MAX_FAILED_LOGINS"]:
            locked_until = (now + timedelta(minutes=current_app.config["LOCKOUT_MINUTES"])).replace(microsecond=0).isoformat()
            attempts = 0
        db.execute("UPDATE users SET failed_attempts = ?, locked_until = ? WHERE id = ?",
                   (attempts, locked_until, user["id"]))
        reason = "inactive" if not user["is_active"] else "bad_password"
        log_event("LOGIN", "user", user["id"], outcome="failure",
                  details={"reason": reason, "locked": bool(locked_until)}, user=user)
        db.commit()
        return jsonify(error=GENERIC_LOGIN_ERROR), 401

    db.execute("UPDATE users SET failed_attempts = 0, locked_until = NULL, last_login_at = ? WHERE id = ?",
               (utcnow(), user["id"]))
    token, csrf = create_session(user["id"])
    log_event("LOGIN", "user", user["id"], user=user)
    db.commit()
    resp = make_response(jsonify(user=public_user(user), csrf_token=csrf))
    set_session_cookie(resp, token)
    return resp


@bp.post("/logout")
@login_required
def logout():
    log_event("LOGOUT", "user", g.user["id"])
    destroy_current_session()
    get_db().commit()
    resp = make_response(jsonify(message="Signed out."))
    clear_session_cookie(resp)
    return resp


@bp.get("/me")
def me():
    if not g.get("user"):
        return jsonify(user=None, session_expired=bool(g.get("session_expired")))
    return jsonify(user=public_user(g.user), csrf_token=g.session["csrf_token"],
                   idle_timeout_minutes=current_app.config["SESSION_IDLE_MINUTES"])


@bp.post("/change-password")
@login_required
def change_password():
    data = json_body()
    current = data.get("current_password") if isinstance(data.get("current_password"), str) else ""
    new = data.get("new_password") if isinstance(data.get("new_password"), str) else ""
    db = get_db()
    if not verify_password(g.user["password_hash"], current):
        log_event("PASSWORD_CHANGE", "user", g.user["id"], outcome="failure", details={"reason": "bad_current"})
        db.commit()
        return jsonify(error="Your current password is incorrect."), 400
    problems = password_problems(new, g.user["email"])
    if current == new:
        problems.append("New password must be different from the current one.")
    if problems:
        return jsonify(error=" ".join(problems), rules=PASSWORD_RULES), 400
    db.execute("UPDATE users SET password_hash = ?, password_changed_at = ? WHERE id = ?",
               (hash_password(new), utcnow(), g.user["id"]))
    destroy_user_sessions(g.user["id"], except_token_hash=g.session["token_hash"])
    log_event("PASSWORD_CHANGE", "user", g.user["id"])
    db.commit()
    return jsonify(message="Password changed. Other sessions have been signed out.")
