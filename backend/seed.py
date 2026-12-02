import os
import sys

from app import create_app
from audit import log_event
from database import get_db, utcnow
from security import encrypt, hash_password

DEMO_USERS = [
    ("admin@uni.ac.uk", "Admin@Demo2026!", "Priya Shah", "admin", None, None),
    ("j.morgan@uni.ac.uk", "Staff@Demo2026!", "Jordan Morgan", "staff", None, None),
    ("a.okafor@uni.ac.uk", "Staff@Demo2026!", "Amara Okafor", "staff", None, None),
    ("s1001@student.uni.ac.uk", "Student@Demo2026!", "Alex Taylor", "student", "S1001", "BSc Computer Science"),
    ("s1002@student.uni.ac.uk", "Student@Demo2026!", "Sam Rivera", "student", "S1002", "BA History"),
]

DEMO_CASES = [
    ("s1001@student.uni.ac.uk", "Academic", "Extension request for COM7033 coursework",
     "I have been unwell for the past week and would like to request a short extension for my coursework.",
     "In Progress", "j.morgan@uni.ac.uk", "Normal"),
    ("s1001@student.uni.ac.uk", "Financial", "Hardship fund application question",
     "I would like advice on applying to the hardship fund as my part-time hours were reduced this term.",
     "New", None, "Normal"),
    ("s1002@student.uni.ac.uk", "Accommodation", "Heating not working in my flat",
     "The heating in my university flat has not worked for five days and it is getting very cold at night.",
     "Awaiting Student", "a.okafor@uni.ac.uk", "High"),
]


def seed(reset=False):
    if reset:
        from config import Config
        for suffix in ("", "-wal", "-shm"):
            if os.path.exists(Config.DATABASE + suffix):
                os.remove(Config.DATABASE + suffix)
    app = create_app()
    with app.test_request_context():
        db = get_db()
        if db.execute("SELECT COUNT(*) FROM users").fetchone()[0]:
            print("Database already has users - nothing seeded. Use --reset to start again.")
            return
        ids = {}
        now = utcnow()
        for email, pw, name, role, sn, course in DEMO_USERS:
            cur = db.execute(
                "INSERT INTO users (email, password_hash, full_name, role, student_number, course, created_at, "
                "password_changed_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (email, hash_password(pw), name, role, sn, course, now, now))
            ids[email] = cur.lastrowid
        for s_email, cat, title, desc, status, staff_email, prio in DEMO_CASES:
            cur = db.execute(
                "INSERT INTO cases (reference, student_id, category, title_enc, description_enc, priority, status, "
                "assigned_staff_id, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                ("tmp-" + title, ids[s_email], cat, encrypt(title), encrypt(desc), prio, status,
                 ids.get(staff_email), now, now))
            cid = cur.lastrowid
            db.execute("UPDATE cases SET reference = ? WHERE id = ?", (f"SSC-2026-{cid:06d}", cid))
            db.execute("INSERT INTO case_status_history (case_id, old_status, new_status, changed_by, changed_at) "
                       "VALUES (?, NULL, 'New', ?, ?)", (cid, ids[s_email], now))
            if status != "New":
                db.execute("INSERT INTO case_status_history (case_id, old_status, new_status, changed_by, changed_at) "
                           "VALUES (?, 'New', ?, ?, ?)", (cid, status, ids[staff_email], now))
            if staff_email:
                db.execute("INSERT INTO case_messages (case_id, author_id, body_enc, created_at) VALUES (?, ?, ?, ?)",
                           (cid, ids[staff_email], encrypt("Thanks for getting in touch - I'm looking into this "
                                                           "for you and will update you shortly."), now))
                db.execute("INSERT INTO case_notes (case_id, author_id, note_enc, created_at) VALUES (?, ?, ?, ?)",
                           (cid, ids[staff_email], encrypt("Initial triage completed. No safeguarding concerns."), now))
        log_event("SEED_DEMO_DATA", "system", None, user={"id": None, "role": "system"})
        db.commit()
    print("Demo data created:\n")
    for email, pw, name, role, *_ in DEMO_USERS:
        print(f"  {role:8} {email:28} {pw}")


if __name__ == "__main__":
    seed(reset="--reset" in sys.argv)
