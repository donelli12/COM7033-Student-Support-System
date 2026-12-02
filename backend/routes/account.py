from flask import Blueprint, g, jsonify

from audit import log_event
from database import get_db, utcnow
from security import decrypt, login_required

bp = Blueprint("account", __name__, url_prefix="/api/account")


@bp.get("/my-data")
@login_required
def my_data():
    db = get_db()
    u = g.user
    export = {
        "generated_at": utcnow(),
        "notice": ("This export contains the personal data the Student Support Service holds about you "
                   "through this system. Internal staff notes are available via a formal subject access "
                   "request to the Data Protection Officer."),
        "profile": {"full_name": u["full_name"], "email": u["email"], "role": u["role"],
                    "student_number": u["student_number"], "course": u["course"],
                    "account_created": u["created_at"], "last_login": u["last_login_at"]},
        "cases": [],
    }
    if u["role"] == "student":
        for c in db.execute("SELECT * FROM cases WHERE student_id = ? ORDER BY id", (u["id"],)):
            msgs = db.execute("SELECT m.*, x.full_name FROM case_messages m JOIN users x ON x.id = m.author_id "
                              "WHERE case_id = ? ORDER BY m.id", (c["id"],)).fetchall()
            export["cases"].append({
                "reference": c["reference"], "category": c["category"], "title": decrypt(c["title_enc"]),
                "description": decrypt(c["description_enc"]), "status": c["status"],
                "submitted_at": c["created_at"], "closed_at": c["closed_at"],
                "preferred_contact": c["preferred_contact"], "consent_to_share": bool(c["consent_to_share"]),
                "messages": [{"from": m["full_name"], "at": m["created_at"], "body": decrypt(m["body_enc"])}
                             for m in msgs],
            })
    log_event("DATA_EXPORT", "user", u["id"])
    db.commit()
    return jsonify(export)
