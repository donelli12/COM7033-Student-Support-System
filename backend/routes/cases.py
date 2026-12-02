from datetime import datetime, timezone

from flask import Blueprint, g, jsonify, request

from audit import log_event
from database import get_db, utcnow
from security import clean_text, decrypt, encrypt, json_body, login_required, roles_required

bp = Blueprint("cases", __name__, url_prefix="/api/cases")

CATEGORIES = ["Academic", "Financial", "Wellbeing", "Disability", "Accommodation", "Other"]
STATUSES = ["New", "In Progress", "Awaiting Student", "Closed"]
PRIORITIES = ["Low", "Normal", "High", "Urgent"]
CONTACT_METHODS = ["Email", "Phone", "In person"]

TRANSITIONS = {
    "New": {"In Progress", "Closed"},
    "In Progress": {"Awaiting Student", "Closed"},
    "Awaiting Student": {"In Progress", "Closed"},
    "Closed": {"In Progress"},
}

NOT_FOUND = ({"error": "Case not found."}, 404)


def _load_case(case_id):
    return get_db().execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()


def can_view(case, user):
    if user["role"] == "admin":
        return True
    if case["is_archived"]:
        return False
    if user["role"] == "student":
        return case["student_id"] == user["id"]
    if user["role"] == "staff":
        return case["assigned_staff_id"] in (None, user["id"])
    return False


def can_work(case, user):
    if case["is_archived"]:
        return False
    if user["role"] == "admin":
        return True
    return user["role"] == "staff" and case["assigned_staff_id"] == user["id"]


def _get_authorised_case(case_id, need="view"):
    case = _load_case(case_id)
    allowed = case is not None and (can_view(case, g.user) if need == "view" else can_work(case, g.user))
    if not allowed:
        if case is not None:
            log_event("CASE_ACCESS_DENIED", "case", case_id, outcome="denied", details={"need": need})
            get_db().commit()
        return None
    return case


def _user_names(db, ids):
    ids = [i for i in set(ids) if i is not None]
    if not ids:
        return {}
    q = "SELECT id, full_name, role FROM users WHERE id IN (%s)" % ",".join("?" * len(ids))
    return {r["id"]: dict(r) for r in db.execute(q, ids)}


def _touch(db, case_id):
    db.execute("UPDATE cases SET updated_at = ? WHERE id = ?", (utcnow(), case_id))


def _set_status(db, case, new_status):
    now = utcnow()
    closed_at = now if new_status == "Closed" else None
    db.execute("UPDATE cases SET status = ?, updated_at = ?, closed_at = ? WHERE id = ?",
               (new_status, now, closed_at, case["id"]))
    db.execute("INSERT INTO case_status_history (case_id, old_status, new_status, changed_by, changed_at) "
               "VALUES (?, ?, ?, ?, ?)", (case["id"], case["status"], new_status, g.user["id"], now))


def serialize_case(case, names, user, detail=False):
    staff_view = user["role"] in ("staff", "admin")
    assigned = names.get(case["assigned_staff_id"])
    out = {
        "id": case["id"],
        "reference": case["reference"],
        "category": case["category"],
        "title": decrypt(case["title_enc"]),
        "status": case["status"],
        "submitted_at": case["created_at"],
        "updated_at": case["updated_at"],
        "closed_at": case["closed_at"],
        "assigned_staff": {"id": assigned["id"], "name": assigned["full_name"]} if assigned else None,
    }
    if staff_view:
        student = names.get(case["student_id"])
        out.update(priority=case["priority"], is_archived=bool(case["is_archived"]),
                   student={"id": case["student_id"], "name": student["full_name"] if student else None})
    if detail:
        out.update(description=decrypt(case["description_enc"]),
                   preferred_contact=case["preferred_contact"],
                   consent_to_share=bool(case["consent_to_share"]))
    return out


@bp.get("/meta")
@login_required
def meta():
    return jsonify(categories=CATEGORIES, statuses=STATUSES, priorities=PRIORITIES,
                   contact_methods=CONTACT_METHODS, transitions={k: sorted(v) for k, v in TRANSITIONS.items()})


@bp.get("")
@login_required
def list_cases():
    db = get_db()
    user = g.user
    where, params = [], []
    if user["role"] == "student":
        where.append("student_id = ?"); params.append(user["id"])
        where.append("is_archived = 0")
    elif user["role"] == "staff":
        scope = request.args.get("scope", "all")
        if scope == "mine":
            where.append("assigned_staff_id = ?"); params.append(user["id"])
        elif scope == "unassigned":
            where.append("assigned_staff_id IS NULL")
        else:
            where.append("(assigned_staff_id = ? OR assigned_staff_id IS NULL)"); params.append(user["id"])
        where.append("is_archived = 0")
    else:
        if request.args.get("archived") == "1":
            where.append("is_archived = 1")
        elif request.args.get("archived") != "all":
            where.append("is_archived = 0")
        if request.args.get("assigned_to"):
            try:
                where.append("assigned_staff_id = ?"); params.append(int(request.args["assigned_to"]))
            except ValueError:
                return jsonify(error="Invalid filter."), 400

    status = request.args.get("status")
    if status:
        if status not in STATUSES:
            return jsonify(error="Invalid status filter."), 400
        where.append("status = ?"); params.append(status)
    category = request.args.get("category")
    if category:
        if category not in CATEGORIES:
            return jsonify(error="Invalid category filter."), 400
        where.append("category = ?"); params.append(category)

    sql = "SELECT * FROM cases"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += (" ORDER BY CASE priority WHEN 'Urgent' THEN 0 WHEN 'High' THEN 1 WHEN 'Normal' THEN 2 ELSE 3 END, "
            "updated_at DESC LIMIT 500")
    rows = db.execute(sql, params).fetchall()
    names = _user_names(db, [r["assigned_staff_id"] for r in rows] + [r["student_id"] for r in rows])
    return jsonify(cases=[serialize_case(r, names, user) for r in rows])


@bp.post("")
@roles_required("student")
def create_case():
    data = json_body()
    errors = {}
    category = data.get("category")
    if category not in CATEGORIES:
        errors["category"] = "Choose a support category."
    title = clean_text(data.get("title"), "title", 5, 120, errors)
    description = clean_text(data.get("description"), "description", 20, 5000, errors)
    contact = data.get("preferred_contact", "Email")
    if contact not in CONTACT_METHODS:
        errors["preferred_contact"] = "Choose a contact method."
    consent = data.get("consent_to_share") is True
    if data.get("privacy_acknowledged") is not True:
        errors["privacy_acknowledged"] = "Please confirm you have read the privacy notice."
    if errors:
        return jsonify(error="Please correct the highlighted fields.", fields=errors), 400

    db = get_db()
    now = utcnow()
    cur = db.execute(
        "INSERT INTO cases (reference, student_id, category, title_enc, description_enc, preferred_contact, "
        "consent_to_share, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("pending-" + now + str(g.user["id"]), g.user["id"], category, encrypt(title), encrypt(description),
         contact, int(consent), now, now),
    )
    case_id = cur.lastrowid
    reference = f"SSC-{datetime.now(timezone.utc).year}-{case_id:06d}"
    db.execute("UPDATE cases SET reference = ? WHERE id = ?", (reference, case_id))
    db.execute("INSERT INTO case_status_history (case_id, old_status, new_status, changed_by, changed_at) "
               "VALUES (?, NULL, 'New', ?, ?)", (case_id, g.user["id"], now))
    log_event("CASE_CREATE", "case", case_id, details={"category": category})
    db.commit()
    return jsonify(id=case_id, reference=reference, message="Your request has been submitted."), 201


@bp.get("/<int:case_id>")
@login_required
def get_case(case_id):
    case = _get_authorised_case(case_id, "view")
    if not case:
        return NOT_FOUND
    db = get_db()
    messages = db.execute("SELECT * FROM case_messages WHERE case_id = ? ORDER BY id", (case_id,)).fetchall()
    history = db.execute("SELECT * FROM case_status_history WHERE case_id = ? ORDER BY id", (case_id,)).fetchall()
    staff_view = g.user["role"] in ("staff", "admin")
    notes = db.execute("SELECT * FROM case_notes WHERE case_id = ? ORDER BY id", (case_id,)).fetchall() if staff_view else []

    ids = [case["assigned_staff_id"], case["student_id"]] + [m["author_id"] for m in messages] \
        + [h["changed_by"] for h in history] + [n["author_id"] for n in notes]
    names = _user_names(db, ids)

    def who(uid):
        u = names.get(uid)
        return {"name": u["full_name"], "role": u["role"]} if u else {"name": "Unknown", "role": None}

    out = serialize_case(case, names, g.user, detail=True)
    out["messages"] = [{"id": m["id"], "body": decrypt(m["body_enc"]), "created_at": m["created_at"],
                        "author": who(m["author_id"])} for m in messages]
    out["history"] = [{"from": h["old_status"], "to": h["new_status"], "at": h["changed_at"],
                       "by": who(h["changed_by"])} for h in history]
    if staff_view:
        student = db.execute("SELECT student_number, course, email FROM users WHERE id = ?",
                             (case["student_id"],)).fetchone()
        out["student"].update(student_number=student["student_number"], course=student["course"],
                              email=student["email"])
        out["internal_notes"] = [{"id": n["id"], "note": decrypt(n["note_enc"]), "created_at": n["created_at"],
                                  "author": who(n["author_id"])} for n in notes]
        out["permissions"] = {
            "can_work": can_work(case, g.user),
            "can_claim": g.user["role"] == "staff" and case["assigned_staff_id"] is None and not case["is_archived"],
            "can_assign": g.user["role"] == "admin" and not case["is_archived"],
            "can_archive": g.user["role"] == "admin" and case["status"] == "Closed" and not case["is_archived"],
        }
    else:
        out["permissions"] = {"can_message": case["status"] != "Closed",
                              "can_withdraw": case["status"] != "Closed"}
    log_event("CASE_VIEW", "case", case_id)
    db.commit()
    return jsonify(case=out)


@bp.post("/<int:case_id>/messages")
@login_required
def add_message(case_id):
    user = g.user
    if user["role"] == "student":
        case = _get_authorised_case(case_id, "view")
        if case and case["status"] == "Closed":
            return jsonify(error="This case is closed. Please submit a new request if you need more help."), 409
    else:
        case = _get_authorised_case(case_id, "work")
    if not case:
        return NOT_FOUND
    errors = {}
    body = clean_text(json_body().get("body"), "body", 1, 3000, errors)
    if errors:
        return jsonify(error="Message cannot be empty or longer than 3000 characters.", fields=errors), 400
    db = get_db()
    db.execute("INSERT INTO case_messages (case_id, author_id, body_enc, created_at) VALUES (?, ?, ?, ?)",
               (case_id, user["id"], encrypt(body), utcnow()))
    _touch(db, case_id)
    if user["role"] == "student" and case["status"] == "Awaiting Student":
        _set_status(db, case, "In Progress")
    log_event("CASE_MESSAGE_ADD", "case", case_id)
    db.commit()
    return jsonify(message="Message added."), 201


@bp.post("/<int:case_id>/notes")
@roles_required("staff", "admin")
def add_note(case_id):
    case = _get_authorised_case(case_id, "work")
    if not case:
        return NOT_FOUND
    errors = {}
    note = clean_text(json_body().get("note"), "note", 1, 5000, errors)
    if errors:
        return jsonify(error="Note cannot be empty or longer than 5000 characters.", fields=errors), 400
    db = get_db()
    db.execute("INSERT INTO case_notes (case_id, author_id, note_enc, created_at) VALUES (?, ?, ?, ?)",
               (case_id, g.user["id"], encrypt(note), utcnow()))
    _touch(db, case_id)
    log_event("CASE_NOTE_ADD", "case", case_id)
    db.commit()
    return jsonify(message="Internal note added."), 201


@bp.patch("/<int:case_id>/status")
@roles_required("staff", "admin")
def update_status(case_id):
    case = _get_authorised_case(case_id, "work")
    if not case:
        return NOT_FOUND
    new_status = json_body().get("status")
    if new_status not in STATUSES:
        return jsonify(error="Invalid status."), 400
    if new_status not in TRANSITIONS[case["status"]]:
        return jsonify(error=f"A case cannot move from '{case['status']}' to '{new_status}'."), 409
    if new_status != "Closed" and case["assigned_staff_id"] is None:
        return jsonify(error="Assign the case to a staff member before working on it."), 409
    db = get_db()
    _set_status(db, case, new_status)
    log_event("CASE_STATUS_CHANGE", "case", case_id, details={"from": case["status"], "to": new_status})
    db.commit()
    return jsonify(message=f"Status changed to {new_status}.")


@bp.patch("/<int:case_id>/priority")
@roles_required("staff", "admin")
def update_priority(case_id):
    case = _get_authorised_case(case_id, "work")
    if not case:
        return NOT_FOUND
    priority = json_body().get("priority")
    if priority not in PRIORITIES:
        return jsonify(error="Invalid priority."), 400
    db = get_db()
    db.execute("UPDATE cases SET priority = ?, updated_at = ? WHERE id = ?", (priority, utcnow(), case_id))
    log_event("CASE_PRIORITY_CHANGE", "case", case_id, details={"from": case["priority"], "to": priority})
    db.commit()
    return jsonify(message=f"Priority set to {priority}.")


@bp.post("/<int:case_id>/claim")
@roles_required("staff")
def claim(case_id):
    case = _get_authorised_case(case_id, "view")
    if not case:
        return NOT_FOUND
    db = get_db()
    cur = db.execute("UPDATE cases SET assigned_staff_id = ?, updated_at = ? "
                     "WHERE id = ? AND assigned_staff_id IS NULL AND is_archived = 0",
                     (g.user["id"], utcnow(), case_id))
    if cur.rowcount == 0:
        return jsonify(error="This case has already been assigned."), 409
    log_event("CASE_CLAIM", "case", case_id)
    db.commit()
    return jsonify(message="Case assigned to you.")


@bp.patch("/<int:case_id>/assign")
@roles_required("admin")
def assign(case_id):
    case = _load_case(case_id)
    if not case or case["is_archived"]:
        return NOT_FOUND
    staff_id = json_body().get("staff_id")
    db = get_db()
    if staff_id is not None:
        staff = db.execute("SELECT id FROM users WHERE id = ? AND role = 'staff' AND is_active = 1",
                           (staff_id,)).fetchone() if isinstance(staff_id, int) else None
        if not staff:
            return jsonify(error="Choose an active support staff member."), 400
    db.execute("UPDATE cases SET assigned_staff_id = ?, updated_at = ? WHERE id = ?", (staff_id, utcnow(), case_id))
    log_event("CASE_ASSIGN", "case", case_id, details={"from": case["assigned_staff_id"], "to": staff_id})
    db.commit()
    return jsonify(message="Case assignment updated.")


@bp.post("/<int:case_id>/withdraw")
@roles_required("student")
def withdraw(case_id):
    case = _get_authorised_case(case_id, "view")
    if not case:
        return NOT_FOUND
    if case["status"] == "Closed":
        return jsonify(error="This case is already closed."), 409
    db = get_db()
    _set_status(db, case, "Closed")
    log_event("CASE_WITHDRAW", "case", case_id)
    db.commit()
    return jsonify(message="Your request has been withdrawn and closed.")


@bp.post("/<int:case_id>/archive")
@roles_required("admin")
def archive(case_id):
    case = _load_case(case_id)
    if not case:
        return NOT_FOUND
    if case["status"] != "Closed":
        return jsonify(error="Only closed cases can be archived."), 409
    if case["is_archived"]:
        return jsonify(error="Case is already archived."), 409
    db = get_db()
    db.execute("UPDATE cases SET is_archived = 1, updated_at = ? WHERE id = ?", (utcnow(), case_id))
    log_event("CASE_ARCHIVE", "case", case_id)
    db.commit()
    return jsonify(message="Case archived.")
