import hashlib
import hmac
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from flask import current_app, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from database import get_db, utcnow


def _dev_key(instance_dir: Path, name: str, generator) -> str:
    instance_dir.mkdir(parents=True, exist_ok=True)
    path = instance_dir / name
    if not path.exists():
        path.write_text(generator())
        path.chmod(0o600)
    return path.read_text().strip()


def load_keys(app):
    instance_dir = Path(app.config["DATABASE"]).parent
    if not app.config.get("SECRET_KEY"):
        app.logger.warning("SSC_SECRET_KEY not set - using a development key from instance/. Do not do this in production.")
        app.config["SECRET_KEY"] = _dev_key(instance_dir, ".secret_key", lambda: secrets.token_hex(32))
    if not app.config.get("ENCRYPTION_KEY"):
        app.logger.warning("SSC_ENCRYPTION_KEY not set - using a development key from instance/. Do not do this in production.")
        app.config["ENCRYPTION_KEY"] = _dev_key(instance_dir, ".encryption_key", lambda: Fernet.generate_key().decode())
    keys = [Fernet(k.strip().encode()) for k in app.config["ENCRYPTION_KEY"].split(",") if k.strip()]
    app.extensions["ssc_cipher"] = MultiFernet(keys)


def encrypt(plaintext: str) -> str:
    return current_app.extensions["ssc_cipher"].encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt(ciphertext: str) -> str:
    try:
        return current_app.extensions["ssc_cipher"].decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except InvalidToken:
        current_app.logger.error("Decryption/integrity check failed for a stored field")
        return "[unavailable - integrity check failed]"


PASSWORD_RULES = "At least 12 characters, including upper-case, lower-case, a number and a symbol."
_COMMON = {"password1234", "password123!", "qwerty123456", "welcome12345", "letmein12345", "university123"}


def password_problems(password: str, email: str = "") -> list:
    problems = []
    if not isinstance(password, str) or len(password) < 12:
        problems.append("Password must be at least 12 characters.")
        return problems
    if len(password) > 128:
        problems.append("Password must be at most 128 characters.")
    if not re.search(r"[A-Z]", password):
        problems.append("Password needs an upper-case letter.")
    if not re.search(r"[a-z]", password):
        problems.append("Password needs a lower-case letter.")
    if not re.search(r"\d", password):
        problems.append("Password needs a number.")
    if not re.search(r"[^A-Za-z0-9]", password):
        problems.append("Password needs a symbol.")
    if password.lower() in _COMMON:
        problems.append("Password is too common.")
    local = email.split("@")[0].lower() if email else ""
    if local and len(local) >= 4 and local in password.lower():
        problems.append("Password must not contain your email name.")
    return problems


def hash_password(password: str) -> str:
    return generate_password_hash(password, method="scrypt")


def verify_password(password_hash: str, password: str) -> bool:
    return check_password_hash(password_hash, password)


_DUMMY_HASH = generate_password_hash("not-a-real-password-Aa1!", method="scrypt")


def burn_password_check(password: str):
    check_password_hash(_DUMMY_HASH, password or "")


def _token_hash(token: str) -> str:
    key = current_app.config["SECRET_KEY"].encode()
    return hmac.new(key, token.encode(), hashlib.sha256).hexdigest()


def create_session(user_id: int):
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    now = utcnow()
    db = get_db()
    db.execute(
        "INSERT INTO sessions (token_hash, user_id, csrf_token, created_at, last_seen_at, ip_address, user_agent) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (_token_hash(token), user_id, csrf, now, now, client_ip(), (request.user_agent.string or "")[:200]),
    )
    return token, csrf


def set_session_cookie(response, token: str):
    cfg = current_app.config
    response.set_cookie(
        cfg["SESSION_COOKIE_NAME"], token,
        max_age=cfg["SESSION_ABSOLUTE_HOURS"] * 3600,
        httponly=True,
        secure=cfg["COOKIE_SECURE"],
        samesite="Strict",
        path="/",
    )


def clear_session_cookie(response):
    response.delete_cookie(current_app.config["SESSION_COOKIE_NAME"], path="/", samesite="Strict")


def load_current_session():
    g.user = None
    g.session = None
    token = request.cookies.get(current_app.config["SESSION_COOKIE_NAME"])
    if not token:
        return
    db = get_db()
    th = _token_hash(token)
    row = db.execute("SELECT * FROM sessions WHERE token_hash = ?", (th,)).fetchone()
    if not row:
        return
    now = datetime.now(timezone.utc)
    created = datetime.fromisoformat(row["created_at"])
    last_seen = datetime.fromisoformat(row["last_seen_at"])
    cfg = current_app.config
    if (now - last_seen > timedelta(minutes=cfg["SESSION_IDLE_MINUTES"])
            or now - created > timedelta(hours=cfg["SESSION_ABSOLUTE_HOURS"])):
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (th,))
        db.commit()
        g.session_expired = True
        return
    user = db.execute("SELECT * FROM users WHERE id = ?", (row["user_id"],)).fetchone()
    if not user or not user["is_active"]:
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (th,))
        db.commit()
        return
    db.execute("UPDATE sessions SET last_seen_at = ? WHERE token_hash = ?", (utcnow(), th))
    db.commit()
    g.user = user
    g.session = row


def destroy_current_session():
    if g.get("session"):
        db = get_db()
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (g.session["token_hash"],))


def destroy_user_sessions(user_id: int, except_token_hash: str = None):
    db = get_db()
    if except_token_hash:
        db.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?", (user_id, except_token_hash))
    else:
        db.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))


def csrf_valid() -> bool:
    sent = request.headers.get("X-CSRF-Token", "")
    return bool(g.get("session")) and hmac.compare_digest(sent, g.session["csrf_token"])


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not g.get("user"):
            msg = "Your session has expired. Please sign in again." if g.get("session_expired") else "Authentication required."
            return jsonify(error=msg), 401
        return fn(*args, **kwargs)
    return wrapper


def roles_required(*roles):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            if g.user["role"] not in roles:
                from audit import log_event
                log_event("ACCESS_DENIED", "endpoint", request.path, outcome="denied",
                          details={"required": list(roles)})
                get_db().commit()
                return jsonify(error="You do not have permission to perform this action."), 403
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def client_ip() -> str:
    return request.remote_addr or "unknown"


class RateLimiter:

    def __init__(self):
        self._hits = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window: int) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True


login_limiter = RateLimiter()


EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(value, field, min_len=1, max_len=255, errors=None):
    if not isinstance(value, str):
        errors[field] = "This field is required."
        return None
    value = _CONTROL_CHARS.sub("", value).strip()
    if len(value) < min_len:
        errors[field] = "This field is required." if min_len == 1 else f"Must be at least {min_len} characters."
        return None
    if len(value) > max_len:
        errors[field] = f"Must be at most {max_len} characters."
        return None
    return value


def json_body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}
