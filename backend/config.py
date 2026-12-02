import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
INSTANCE_DIR = BASE_DIR / "instance"


def _env_bool(name, default=False):
    return os.environ.get(name, str(default)).strip().lower() in ("1", "true", "yes")


class Config:
    SECRET_KEY = os.environ.get("SSC_SECRET_KEY")
    ENCRYPTION_KEY = os.environ.get("SSC_ENCRYPTION_KEY")

    DATABASE = os.environ.get("SSC_DATABASE", str(INSTANCE_DIR / "support.db"))

    SESSION_COOKIE_NAME = "ssc_session"
    COOKIE_SECURE = _env_bool("SSC_COOKIE_SECURE", False)
    SESSION_IDLE_MINUTES = int(os.environ.get("SSC_SESSION_IDLE_MINUTES", 15))
    SESSION_ABSOLUTE_HOURS = int(os.environ.get("SSC_SESSION_ABSOLUTE_HOURS", 8))

    MAX_FAILED_LOGINS = int(os.environ.get("SSC_MAX_FAILED_LOGINS", 5))
    LOCKOUT_MINUTES = int(os.environ.get("SSC_LOCKOUT_MINUTES", 15))
    LOGIN_RATE_LIMIT = int(os.environ.get("SSC_LOGIN_RATE_LIMIT", 10))
    LOGIN_RATE_WINDOW_SECONDS = int(os.environ.get("SSC_LOGIN_RATE_WINDOW", 300))
    ALLOWED_EMAIL_DOMAIN = os.environ.get("SSC_ALLOWED_EMAIL_DOMAIN", "")

    MAX_CONTENT_LENGTH = 64 * 1024

    FRONTEND_DIST = Path(os.environ.get("SSC_FRONTEND_DIST", BASE_DIR.parent / "frontend" / "dist"))

    TESTING = False


class TestConfig(Config):
    TESTING = True
    LOGIN_RATE_LIMIT = 1000
