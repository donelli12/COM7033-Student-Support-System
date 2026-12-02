import os

from flask import Flask, g, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException

import database
from audit import log_event
from config import Config
from routes import account, admin, auth, cases
from security import csrf_valid, load_current_session, load_keys

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
CSRF_EXEMPT = {"/api/auth/login", "/api/auth/register"}


def create_app(config_object=Config, overrides=None):
    app = Flask(__name__, static_folder=None)
    app.config.from_object(config_object)
    if overrides:
        app.config.update(overrides)

    database.init_app(app)
    load_keys(app)

    for bp in (auth.bp, cases.bp, admin.bp, account.bp):
        app.register_blueprint(bp)

    @app.before_request
    def before():
        if not request.path.startswith("/api/"):
            return None
        load_current_session()
        if request.method in UNSAFE_METHODS:
            if not request.is_json:
                return jsonify(error="Requests must be JSON."), 415
            if request.path not in CSRF_EXEMPT and g.get("user") and not csrf_valid():
                log_event("CSRF_REJECTED", "endpoint", request.path, outcome="denied")
                database.get_db().commit()
                return jsonify(error="Security token missing or invalid. Please refresh the page."), 403
        return None

    @app.after_request
    def security_headers(resp):
        h = resp.headers
        h["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
            "connect-src 'self'; font-src 'self'; object-src 'none'; frame-ancestors 'none'; "
            "base-uri 'self'; form-action 'self'"
        )
        h["X-Content-Type-Options"] = "nosniff"
        h["X-Frame-Options"] = "DENY"
        h["Referrer-Policy"] = "no-referrer"
        h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        h["Cross-Origin-Opener-Policy"] = "same-origin"
        if request.path.startswith("/api/"):
            h["Cache-Control"] = "no-store"
            h["Pragma"] = "no-cache"
        if app.config["COOKIE_SECURE"]:
            h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return resp

    @app.errorhandler(HTTPException)
    def http_error(e):
        if request.path.startswith("/api/"):
            messages = {404: "Not found.", 405: "Method not allowed.", 413: "Request too large."}
            return jsonify(error=messages.get(e.code, e.name)), e.code
        return e

    @app.errorhandler(Exception)
    def unhandled(e):
        app.logger.exception("Unhandled error")
        return jsonify(error="An unexpected error occurred. Please try again."), 500

    @app.get("/api/health")
    def health():
        return jsonify(status="ok")

    dist = app.config["FRONTEND_DIST"]

    @app.get("/", defaults={"path": ""})
    @app.get("/<path:path>")
    def spa(path):
        if path.startswith("api/"):
            return jsonify(error="Not found."), 404
        if not dist.exists():
            return ("Frontend not built. Run 'npm run build' in /frontend, or use 'npm run dev' "
                    "and open http://localhost:5173."), 200
        target = dist / path
        if path and target.is_file():
            return send_from_directory(dist, path)
        return send_from_directory(dist, "index.html")

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)),
                    debug=os.environ.get("FLASK_DEBUG") == "1")
