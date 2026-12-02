import hashlib
import json

from flask import g, has_request_context

from database import get_db, utcnow

GENESIS_HASH = "0" * 64


def _compute_hash(prev_hash, ts, user_id, user_role, action, entity_type, entity_id, outcome, ip, details):
    payload = json.dumps(
        [prev_hash, ts, user_id, user_role, action, entity_type, entity_id, outcome, ip, details],
        separators=(",", ":"), sort_keys=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def log_event(action, entity_type=None, entity_id=None, outcome="success", details=None, user=None):
    from security import client_ip

    db = get_db()
    if user is None and has_request_context():
        user = g.get("user")
    user_id = user["id"] if user else None
    user_role = user["role"] if user else None
    ip = client_ip() if has_request_context() else "system"
    ts = utcnow()
    details_json = json.dumps(details, sort_keys=True) if details else None
    entity_id = str(entity_id) if entity_id is not None else None

    last = db.execute("SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
    prev_hash = last["entry_hash"] if last else GENESIS_HASH
    entry_hash = _compute_hash(prev_hash, ts, user_id, user_role, action, entity_type,
                               entity_id, outcome, ip, details_json)
    db.execute(
        "INSERT INTO audit_log (timestamp, user_id, user_role, action, entity_type, entity_id, outcome, "
        "ip_address, details, prev_hash, entry_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (ts, user_id, user_role, action, entity_type, entity_id, outcome, ip, details_json, prev_hash, entry_hash),
    )


def verify_chain(db):
    prev = GENESIS_HASH
    count = 0
    for row in db.execute("SELECT * FROM audit_log ORDER BY id ASC"):
        expected = _compute_hash(prev, row["timestamp"], row["user_id"], row["user_role"], row["action"],
                                 row["entity_type"], row["entity_id"], row["outcome"], row["ip_address"],
                                 row["details"])
        if row["prev_hash"] != prev or row["entry_hash"] != expected:
            return False, count, row["id"]
        prev = row["entry_hash"]
        count += 1
    return True, count, None
