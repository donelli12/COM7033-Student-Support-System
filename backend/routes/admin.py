import json

from flask import Blueprint, g, jsonify, request

from audit import log_event, verify_chain
from database import get_db, utcnow
from security import (EMAIL_RE, clean_text, destroy_user_sessions, hash_password, json_body,
                      password_problems, roles_required)

bp = Blueprint("admin", __name__, url_prefix="/api/admin")

ROLES = ["student", "staff", "admin"]


def _user_row(u):
    return {
        "id": u["id"], "email": u["email"], "full_name": u["full_name"], "role": u["role"],
        "student_number": u["student_number"], "course": u["course"], "is_active": bool(u["is_active"]),
        "locked": bool(u["locked_until"] and u["locked_until"] > utcnow()),
        "created_at": u["created_at"], "last_login_at": u["last_login_at"],
    }


@bp.get("/users")
@roles_required("admin")
def list_users():
    role = request.args.get("role")
    db = get_db()
    if role:
        if role not in ROLES:
            return jsonify(error="Invalid role filter."), 400
        rows = db.execute("SELECT * FROM users WHERE role = ? ORDER BY full_name", (role,)).fetchall()
    else:
        rows = db.execute("SELECT * FROM users ORDER BY role, full_name").fetchall()
    return jsonify(users=[_user_row(r) for r in rows])


@bp.post("/users")
@roles_required("admin")
def create_user():
    data = json_body()
    errors = {}
    full_name = clean_text(data.get("full_name"), "full_name", 2, 100, errors)
    email = clean_text(data.get("email"), "email", 5, 254, errors)
    role = data.get("role")
    password = data.get("password") if isinstance(data.get("password"), str) else ""
    if role not in ROLES:
        errors["role"] = "Choose a role."
    if email and not EMAIL_RE.match(email):
        errors["email"] = "Enter a valid email address."
    student_number = course = None
    if role == "student":
        student_number = clean_text(data.get("student_number"), "student_number", 4, 20, errors)
        course = clean_text(data.get("course"), "course", 2, 120, errors)
    problems = password_problems(password, email or "")
    if problems:
        errors["password"] = " ".join(problems)
    if errors:
        return jsonify(error="Please correct the highlighted fields.", fields=errors), 400
    db = get_db()
    if db.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone():
        return jsonify(error="A user with this email already exists.", fields={"email": "Already in use."}), 409
    now = utcnow()
    cur = db.execute(
        "INSERT INTO users (email, password_hash, full_name, role, student_number, course, created_at, "
        "password_changed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (email.lower(), hash_password(password), full_name, role,
         student_number.upper() if student_number else None, course, now, now),
    )
    log_event("USER_CREATE", "user", cur.lastrowid, details={"role": role})
    db.commit()
    return jsonify(message="User created.", id=cur.lastrowid), 201


@bp.patch("/users/<int:user_id>")
@roles_required("admin")
def update_user(user_id):
    data = json_body()
    db = get_db()
    target = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not target:
        return jsonify(error="User not found."), 404
    if user_id == g.user["id"]:
        return jsonify(error="You cannot change your own role or status. Ask another administrator."), 403
    changes = {}
    if "role" in data:
        if data["role"] not in ROLES:
            return jsonify(error="Invalid role."), 400
        if data["role"] == "student" and not target["student_number"]:
            return jsonify(error="Staff accounts cannot be converted to students."), 400
        changes["role"] = data["role"]
    if "is_active" in data:
        if not isinstance(data["is_active"], bool):
            return jsonify(error="Invalid status."), 400
        changes["is_active"] = int(data["is_active"])
    if not changes:
        return jsonify(error="Nothing to update."), 400
    sets = ", ".join(f"{k} = ?" for k in changes)
    db.execute(f"UPDATE users SET {sets} WHERE id = ?", (*changes.values(), user_id))
    if changes.get("is_active") == 0 or "role" in changes:
        destroy_user_sessions(user_id)
    if changes.get("is_active") == 0 and target["role"] == "staff":
        db.execute("UPDATE cases SET assigned_staff_id = NULL, updated_at = ? "
                   "WHERE assigned_staff_id = ? AND status != 'Closed'", (utcnow(), user_id))
    log_event("USER_UPDATE", "user", user_id,
              details={k: {"from": target[k], "to": v} for k, v in changes.items()})
    db.commit()
    return jsonify(message="User updated.")


@bp.post("/users/<int:user_id>/unlock")
@roles_required("admin")
def unlock_user(user_id):
    db = get_db()
    cur = db.execute("UPDATE users SET failed_attempts = 0, locked_until = NULL WHERE id = ?", (user_id,))
    if cur.rowcount == 0:
        return jsonify(error="User not found."), 404
    log_event("USER_UNLOCK", "user", user_id)
    db.commit()
    return jsonify(message="Account unlocked.")


@bp.get("/stats")
@roles_required("admin")
def stats():
    db = get_db()
    by_status = {r["status"]: r["n"] for r in db.execute(
        "SELECT status, COUNT(*) n FROM cases WHERE is_archived = 0 GROUP BY status")}
    by_category = {r["category"]: r["n"] for r in db.execute(
        "SELECT category, COUNT(*) n FROM cases WHERE is_archived = 0 GROUP BY category")}
    unassigned = db.execute("SELECT COUNT(*) n FROM cases WHERE assigned_staff_id IS NULL AND status != 'Closed' "
                            "AND is_archived = 0").fetchone()["n"]
    workload = [dict(r) for r in db.execute(
        "SELECT u.id, u.full_name, COUNT(c.id) open_cases FROM users u LEFT JOIN cases c "
        "ON c.assigned_staff_id = u.id AND c.status != 'Closed' AND c.is_archived = 0 "
        "WHERE u.role = 'staff' AND u.is_active = 1 GROUP BY u.id ORDER BY u.full_name")]
    failed_logins = db.execute("SELECT COUNT(*) n FROM audit_log WHERE action = 'LOGIN' AND outcome != 'success' "
                               "AND timestamp >= datetime('now', '-1 day')").fetchone()["n"]
    return jsonify(by_status=by_status, by_category=by_category, unassigned_open=unassigned,
                   staff_workload=workload, failed_logins_24h=failed_logins)


@bp.get("/audit")
@roles_required("admin")
def audit_log():
    db = get_db()
    where, params = [], []
    action = request.args.get("action")
    if action:
        where.append("a.action = ?"); params.append(action[:50])
    outcome = request.args.get("outcome")
    if outcome in ("success", "failure", "denied"):
        where.append("a.outcome = ?"); params.append(outcome)
    try:
        limit = min(max(int(request.args.get("limit", 100)), 1), 500)
        offset = max(int(request.args.get("offset", 0)), 0)
    except ValueError:
        return jsonify(error="Invalid paging parameters."), 400
    sql = ("SELECT a.*, u.full_name, u.email FROM audit_log a LEFT JOIN users u ON u.id = a.user_id"
           + (" WHERE " + " AND ".join(where) if where else "")
           + " ORDER BY a.id DESC LIMIT ? OFFSET ?")
    rows = db.execute(sql, (*params, limit, offset)).fetchall()
    total = db.execute("SELECT COUNT(*) n FROM audit_log a" + (" WHERE " + " AND ".join(where) if where else ""),
                       params).fetchone()["n"]
    actions = [r["action"] for r in db.execute("SELECT DISTINCT action FROM audit_log ORDER BY action")]
    entries = [{
        "id": r["id"], "timestamp": r["timestamp"], "user": r["full_name"] or "—", "email": r["email"],
        "role": r["user_role"], "action": r["action"], "entity_type": r["entity_type"],
        "entity_id": r["entity_id"], "outcome": r["outcome"], "ip_address": r["ip_address"],
        "details": json.loads(r["details"]) if r["details"] else None, "hash": r["entry_hash"][:12],
    } for r in rows]
    log_event("AUDIT_VIEW", "audit_log", None)
    db.commit()
    return jsonify(entries=entries, total=total, actions=actions)


@bp.get("/audit/verify")
@roles_required("admin")
def audit_verify():
    db = get_db()
    ok, count, bad_id = verify_chain(db)
    log_event("AUDIT_VERIFY", "audit_log", None, outcome="success" if ok else "failure",
              details={"checked": count, "first_bad_id": bad_id})
    db.commit()
    return jsonify(valid=ok, entries_checked=count, first_invalid_entry=bad_id)
