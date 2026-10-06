"""Legacy web adapter retained for the existing regression suite."""

import secrets
from datetime import date

from flask import Flask, abort, flash, redirect, request, session, url_for

import config
from .db import initialize_database
from .runtime import configure_runtime


def _load_or_create_secret(instance_dir):
    secret_file = instance_dir / "secret.key"
    if secret_file.exists():
        return secret_file.read_text(encoding="utf-8").strip()
    value = secrets.token_urlsafe(48)
    secret_file.write_text(value, encoding="utf-8")
    return value


def create_app():
    instance_dir = config.INSTANCE_DIR
    instance_dir.mkdir(parents=True, exist_ok=True)
    config.ATTACHMENT_DIR.mkdir(parents=True, exist_ok=True)
    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    configure_runtime(instance_dir)

    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
        instance_path=str(instance_dir),
    )
    app.config["SECRET_KEY"] = _load_or_create_secret(instance_dir)
    app.config["DATABASE"] = str(config.DATABASE_PATH)
    app.config["ATTACHMENT_DIR"] = str(config.ATTACHMENT_DIR)
    app.config["BACKUP_DIR"] = str(config.BACKUP_DIR)
    app.config["MAX_CONTENT_LENGTH"] = config.MAX_CONTENT_LENGTH
    app.config["MAX_ATTACHMENT_BYTES"] = config.MAX_ATTACHMENT_BYTES
    app.config["MAX_ATTACHMENTS_PER_CERTIFICATE"] = config.MAX_ATTACHMENTS_PER_CERTIFICATE
    app.config["SCHEMA_VERSION"] = config.SCHEMA_VERSION
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    initialize_database(app)

    from .routes.auth import bp as auth_bp
    from .routes.dashboard import bp as dashboard_bp
    from .routes.certificates import bp as certificates_bp
    from .routes.categories import bp as categories_bp
    from .routes.attachments import bp as attachments_bp
    from .routes.data_management import bp as data_management_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(certificates_bp)
    app.register_blueprint(categories_bp)
    app.register_blueprint(attachments_bp)
    app.register_blueprint(data_management_bp)

    @app.before_request
    def protect_state_changes():
        if request.method == "POST":
            expected = session.get("_csrf_token")
            supplied = request.form.get("_csrf_token", "")
            if not expected or not secrets.compare_digest(expected, supplied):
                abort(400, description="表单已过期，请刷新页面后重试。")

    @app.context_processor
    def inject_template_values():
        if "_csrf_token" not in session:
            session["_csrf_token"] = secrets.token_urlsafe(32)
        return {"csrf_token": session["_csrf_token"], "now_label": date.today().strftime("%Y年%m月%d日")}

    @app.errorhandler(413)
    def request_too_large(_error):
        flash("上传内容超过系统限制。单个附件请控制在10 MB以内。", "error")
        return redirect(request.referrer or url_for("dashboard.home"))

    return app
