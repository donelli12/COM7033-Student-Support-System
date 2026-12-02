import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app
from config import TestConfig
from database import get_db, utcnow
from security import hash_password

PW = "Correct-Horse-9!"


@pytest.fixture
def app(tmp_path):
    app = create_app(TestConfig, {"DATABASE": str(tmp_path / "test.db")})
    with app.app_context():
        db = get_db()
        for email, role, sn in [("admin@uni.ac.uk", "admin", None), ("staff1@uni.ac.uk", "staff", None),
                                ("staff2@uni.ac.uk", "staff", None), ("stu1@uni.ac.uk", "student", "S1"),
                                ("stu2@uni.ac.uk", "student", "S2")]:
            db.execute("INSERT INTO users (email, password_hash, full_name, role, student_number, course, created_at) "
                       "VALUES (?, ?, ?, ?, ?, ?, ?)", (email, hash_password(PW), email.split("@")[0].title(), role,
                                                        sn, "BSc Test" if sn else None, utcnow()))
        db.commit()
    return app


class Client:
    def __init__(self, app):
        self.c = app.test_client()
        self.csrf = None

    def login(self, email, password=PW):
        r = self.c.post("/api/auth/login", json={"email": email, "password": password})
        if r.status_code == 200:
            self.csrf = r.get_json()["csrf_token"]
        return r

    def get(self, url):
        return self.c.get(url)

    def send(self, method, url, body=None, csrf=True):
        headers = {"X-CSRF-Token": self.csrf} if csrf and self.csrf else {}
        return self.c.open(url, method=method, json=body or {}, headers=headers)


def as_user(app, email):
    c = Client(app)
    assert c.login(email).status_code == 200
    return c


def new_case(app, student="stu1@uni.ac.uk"):
    c = as_user(app, student)
    r = c.send("POST", "/api/cases", {"category": "Wellbeing", "title": "Struggling this term",
                                      "description": "I have been finding things very difficult recently.",
                                      "privacy_acknowledged": True})
    assert r.status_code == 201, r.get_json()
    return r.get_json()["id"], c


def test_login_generic_error_and_no_enumeration(app):
    c = Client(app)
    a = c.login("stu1@uni.ac.uk", "wrong-password")
    b = c.login("nobody@uni.ac.uk", "wrong-password")
    assert a.status_code == b.status_code == 401
    assert a.get_json()["error"] == b.get_json()["error"]


def test_account_lockout_after_five_failures(app):
    c = Client(app)
    for _ in range(5):
        c.login("stu1@uni.ac.uk", "wrong-password")
    assert c.login("stu1@uni.ac.uk").status_code == 423


def test_password_policy_on_register(app):
    r = Client(app).c.post("/api/auth/register", json={"full_name": "New Person", "email": "new@uni.ac.uk",
                                                      "student_number": "S9", "course": "BA", "password": "short"})
    assert r.status_code == 400 and "password" in r.get_json()["fields"]


def test_session_cookie_flags(app):
    r = Client(app).login("stu1@uni.ac.uk")
    cookie = r.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie


def test_logout_invalidates_server_session(app):
    c = as_user(app, "stu1@uni.ac.uk")
    assert c.send("POST", "/api/auth/logout").status_code == 200
    assert c.get("/api/cases").status_code == 401


def test_csrf_token_required(app):
    c = as_user(app, "stu1@uni.ac.uk")
    r = c.send("POST", "/api/cases", {"category": "Other"}, csrf=False)
    assert r.status_code == 403


def test_non_json_rejected(app):
    c = as_user(app, "stu1@uni.ac.uk")
    r = c.c.post("/api/cases", data="category=Other", content_type="application/x-www-form-urlencoded",
                 headers={"X-CSRF-Token": c.csrf})
    assert r.status_code == 415


def test_security_headers(app):
    r = Client(app).get("/api/health")
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]
    assert r.headers["Cache-Control"] == "no-store"


def test_student_cannot_see_other_students_case(app):
    case_id, _ = new_case(app, "stu1@uni.ac.uk")
    other = as_user(app, "stu2@uni.ac.uk")
    assert other.get(f"/api/cases/{case_id}").status_code == 404
    assert other.get("/api/cases").get_json()["cases"] == []


def test_student_never_receives_internal_notes(app):
    case_id, student = new_case(app)
    staff = as_user(app, "staff1@uni.ac.uk")
    assert staff.send("POST", f"/api/cases/{case_id}/claim").status_code == 200
    assert staff.send("POST", f"/api/cases/{case_id}/notes", {"note": "Confidential: refer to GP"}).status_code == 201
    body = student.get(f"/api/cases/{case_id}").get_data(as_text=True)
    assert "internal_notes" not in body and "refer to GP" not in body and "priority" not in body


def test_student_cannot_call_staff_endpoints(app):
    case_id, student = new_case(app)
    assert student.send("POST", f"/api/cases/{case_id}/notes", {"note": "x"}).status_code == 403
    assert student.send("PATCH", f"/api/cases/{case_id}/status", {"status": "Closed"}).status_code == 403
    assert student.get("/api/admin/users").status_code == 403


def test_staff_cannot_work_on_colleagues_case(app):
    case_id, _ = new_case(app)
    s1 = as_user(app, "staff1@uni.ac.uk")
    s1.send("POST", f"/api/cases/{case_id}/claim")
    s2 = as_user(app, "staff2@uni.ac.uk")
    assert s2.get(f"/api/cases/{case_id}").status_code == 404
    assert s2.send("POST", f"/api/cases/{case_id}/notes", {"note": "x"}).status_code == 404
    assert s2.send("POST", f"/api/cases/{case_id}/claim").status_code == 404


def test_invalid_status_transition_rejected(app):
    case_id, _ = new_case(app)
    s1 = as_user(app, "staff1@uni.ac.uk")
    s1.send("POST", f"/api/cases/{case_id}/claim")
    assert s1.send("PATCH", f"/api/cases/{case_id}/status", {"status": "Awaiting Student"}).status_code == 409
    assert s1.send("PATCH", f"/api/cases/{case_id}/status", {"status": "In Progress"}).status_code == 200


def test_student_reply_moves_case_back_to_in_progress(app):
    case_id, student = new_case(app)
    s1 = as_user(app, "staff1@uni.ac.uk")
    s1.send("POST", f"/api/cases/{case_id}/claim")
    s1.send("PATCH", f"/api/cases/{case_id}/status", {"status": "In Progress"})
    s1.send("PATCH", f"/api/cases/{case_id}/status", {"status": "Awaiting Student"})
    student.send("POST", f"/api/cases/{case_id}/messages", {"body": "Here is the information"})
    assert student.get(f"/api/cases/{case_id}").get_json()["case"]["status"] == "In Progress"


def test_deactivated_user_loses_access_immediately(app):
    student = as_user(app, "stu1@uni.ac.uk")
    admin = as_user(app, "admin@uni.ac.uk")
    with app.app_context():
        uid = get_db().execute("SELECT id FROM users WHERE email='stu1@uni.ac.uk'").fetchone()[0]
    assert admin.send("PATCH", f"/api/admin/users/{uid}", {"is_active": False}).status_code == 200
    assert student.get("/api/cases").status_code == 401


def test_admin_cannot_change_own_role(app):
    admin = as_user(app, "admin@uni.ac.uk")
    with app.app_context():
        uid = get_db().execute("SELECT id FROM users WHERE email='admin@uni.ac.uk'").fetchone()[0]
    assert admin.send("PATCH", f"/api/admin/users/{uid}", {"is_active": False}).status_code == 403


def test_sensitive_fields_encrypted_at_rest(app):
    new_case(app)
    raw = sqlite3.connect(app.config["DATABASE"]).execute("SELECT title_enc, description_enc FROM cases").fetchone()
    assert "Struggling" not in raw[0] and "difficult" not in raw[1]
    assert raw[1].startswith("gAAAA")


def test_audit_chain_valid_and_append_only(app):
    new_case(app)
    admin = as_user(app, "admin@uni.ac.uk")
    assert admin.get("/api/admin/audit/verify").get_json()["valid"] is True
    conn = sqlite3.connect(app.config["DATABASE"])
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE audit_log SET action = 'TAMPERED' WHERE id = 1")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM audit_log")


def test_audit_tampering_detected(app):
    new_case(app)
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.execute("DROP TRIGGER audit_no_update")
    conn.execute("UPDATE audit_log SET user_id = 999 WHERE id = 2")
    conn.commit()
    admin = as_user(app, "admin@uni.ac.uk")
    result = admin.get("/api/admin/audit/verify").get_json()
    assert result["valid"] is False and result["first_invalid_entry"] == 2


def test_case_view_is_audited_without_content(app):
    case_id, student = new_case(app)
    student.get(f"/api/cases/{case_id}")
    conn = sqlite3.connect(app.config["DATABASE"])
    rows = conn.execute("SELECT action, details FROM audit_log").fetchall()
    assert ("CASE_VIEW", None) in rows
    assert not any(d and "difficult" in d for _, d in rows)


def test_subject_access_export(app):
    _, student = new_case(app)
    data = student.get("/api/account/my-data").get_json()
    assert data["cases"][0]["description"].startswith("I have been")
