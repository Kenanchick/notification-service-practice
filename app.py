from hmac import compare_digest
import os
from pathlib import Path
import secrets

from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.exceptions import RequestEntityTooLarge

from delivery import send_notification
from journal import Journal
from notification import CHANNELS, MAX_FILE_SIZE, read_notification
from settings import load_settings

ROOT = Path(__file__).resolve().parent
STATUSES = {
    "sent": "Принято сервисом",
    "demo": "Проверено",
    "error": "Ошибка отправки",
    "unknown": "Не подтверждено",
}


def create_app(log_path: Path | None = None) -> Flask:
    config_path = os.environ.get("NOTIFICATIONS_CONFIG")
    settings = load_settings(Path(config_path) if config_path else ROOT / "config.toml", required=bool(config_path))
    journal = Journal(log_path if log_path is not None else ROOT / "data" / "notifications.jsonl")
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=secrets.token_hex(32),
        MAX_CONTENT_LENGTH=MAX_FILE_SIZE + 256 * 1024,
        SESSION_COOKIE_SAMESITE="Strict",
        TRUSTED_HOSTS=["127.0.0.1", "localhost"],
    )

    def page(values=None, error=None):
        token = session.setdefault("form_token", secrets.token_hex(32))
        try:
            rows = journal.recent()
            journal_error = False
        except OSError:
            rows = []
            journal_error = True
        return render_template(
            "index.html", values=values or {}, error=error, form_token=token,
            mode=settings.mode, statuses=STATUSES, channels=CHANNELS,
            rows=rows, journal_error=journal_error,
        )

    @app.get("/")
    def index():
        return page()

    @app.post("/")
    def send():
        expected = session.get("form_token", "")
        supplied = request.form.get("form_token", "")
        if not expected or not compare_digest(supplied.encode(), expected.encode()):
            return page(error="Обновите страницу и заполните форму заново."), 400
        try:
            notification = read_notification(request.form, request.files)
        except ValueError as exc:
            return page(request.form, str(exc)), 400

        try:
            journal.prepare()
        except OSError:
            return page(request.form, "Журнал недоступен. Проверьте права на папку data."), 503

        result = send_notification(notification, settings)
        try:
            journal.append(notification, result)
        except OSError:
            flash(f"{result.detail} Не удалось сохранить запись в журнале.", "unknown")
        else:
            flash(result.detail, result.status)
        return redirect(url_for("index"), code=303)

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(_error):
        return page(error="Файл должен быть не больше 8 МБ."), 413

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=8000)
