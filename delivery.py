from contextlib import suppress
from dataclasses import dataclass
from email.message import EmailMessage
import mimetypes
import re
import smtplib
import ssl

import requests

from notification import Notification, is_email
from settings import MailSettings, Settings, TelegramSettings


@dataclass(frozen=True)
class Result:
    status: str
    detail: str


def send_notification(notification: Notification, settings: Settings) -> Result:
    if settings.mode == "demo":
        return Result("demo", "Данные проверены. Отправка отключена в демонстрационном режиме.")
    if notification.channel == "email":
        return send_email(notification, settings.smtp, settings.timeout)
    return send_telegram(notification, settings.telegram, settings.timeout)


def send_email(notification: Notification, smtp: MailSettings, timeout: int) -> Result:
    if not smtp.host or not is_email(smtp.sender):
        return Result("error", "Укажите адрес SMTP-сервера и отправителя в config.toml.")
    if bool(smtp.username) != bool(smtp.password):
        return Result("error", "В настройках SMTP должны быть указаны и логин, и пароль.")
    if smtp.security == "none" and smtp.password:
        return Result("error", "Для входа на SMTP-сервер выберите starttls или ssl.")

    message = EmailMessage()
    message["From"] = smtp.sender
    message["To"] = notification.recipient
    message["Subject"] = notification.subject
    message.set_content(notification.message)
    if notification.attachment:
        attachment = notification.attachment
        mime_type = mimetypes.guess_type(attachment.name)[0] or "application/octet-stream"
        major, minor = mime_type.split("/", 1)
        message.add_attachment(attachment.content, major, minor, filename=attachment.name)

    client = None
    transmitting = False
    try:
        if smtp.security == "ssl":
            client = smtplib.SMTP_SSL(smtp.host, smtp.port, timeout=timeout, context=ssl.create_default_context())
        else:
            client = smtplib.SMTP(smtp.host, smtp.port, timeout=timeout)
            if smtp.security == "starttls":
                client.starttls(context=ssl.create_default_context())
        if smtp.username:
            client.login(smtp.username, smtp.password)
        transmitting = True
        refused = client.send_message(message)
        if refused:
            return Result("error", "Почтовый сервер отклонил адрес получателя.")
    except smtplib.SMTPAuthenticationError:
        return Result("error", "Почтовый сервер отклонил вход. Проверьте логин и пароль.")
    except smtplib.SMTPRecipientsRefused:
        return Result("error", "Почтовый сервер отклонил адрес получателя.")
    except (smtplib.SMTPResponseException, smtplib.SMTPNotSupportedError):
        return Result("error", "Почтовый сервер отклонил отправку. Проверьте настройки SMTP.")
    except (OSError, smtplib.SMTPException):
        if transmitting:
            return Result("unknown", "Связь с SMTP прервалась во время отправки. Проверьте, дошло ли письмо.")
        return Result("error", "Не удалось подключиться к почтовому серверу. Проверьте адрес, порт и тип соединения.")
    finally:
        if client is not None:
            with suppress(OSError):
                client.close()
    return Result("sent", "Почтовый сервер принял письмо.")


def send_telegram(notification: Notification, telegram: TelegramSettings, timeout: int) -> Result:
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", telegram.token):
        return Result("error", "Укажите токен бота Telegram в config.toml.")

    data = {"chat_id": notification.recipient}
    files = None
    if notification.attachment:
        method = "sendDocument"
        data["caption"] = notification.message
        attachment = notification.attachment
        files = {"document": (attachment.name, attachment.content, "application/octet-stream")}
    else:
        method = "sendMessage"
        data["text"] = notification.message

    url = f"{telegram.api_url.rstrip('/')}/bot{telegram.token}/{method}"
    try:
        response = requests.post(url, data=data, files=files, timeout=timeout, allow_redirects=False)
        answer = response.json()
    except requests.ReadTimeout:
        return Result("unknown", "Telegram не ответил вовремя. Проверьте, появилось ли сообщение в чате.")
    except requests.exceptions.JSONDecodeError:
        return Result("unknown", "Telegram вернул ответ, по которому нельзя проверить результат отправки.")
    except requests.RequestException:
        return Result("error", "Не удалось выполнить запрос к Telegram. Проверьте подключение и адрес API.")

    if isinstance(answer, dict) and 200 <= response.status_code < 300 and answer.get("ok") is True:
        return Result("sent", "Telegram принял сообщение.")
    details = {
        400: "Telegram отклонил запрос. Проверьте Chat ID и запустите чат с ботом.",
        401: "Telegram отклонил токен бота.",
        403: "Бот не может писать в этот чат. Проверьте его права.",
        429: "Telegram просит повторить отправку позже.",
    }
    return Result("error", details.get(response.status_code, "Telegram отклонил отправку."))
