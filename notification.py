from dataclasses import dataclass
from email.errors import HeaderParseError
from email.headerregistry import Address
import re

from werkzeug.datastructures import FileStorage, MultiDict

MAX_FILE_SIZE = 8 * 1024 * 1024
CHANNELS = {"email": "Почта", "telegram": "Telegram"}


@dataclass(frozen=True)
class Attachment:
    name: str
    content: bytes


@dataclass(frozen=True)
class Notification:
    channel: str
    recipient: str
    subject: str
    message: str
    attachment: Attachment | None = None


def is_email(value: str) -> bool:
    if not value or len(value) > 254 or any(char.isspace() for char in value):
        return False
    try:
        address = Address(addr_spec=value)
        return bool(address.username and address.domain)
    except (ValueError, HeaderParseError):
        return False


def read_notification(form: MultiDict, files: MultiDict[str, FileStorage]) -> Notification:
    channel = form.get("channel", "")
    recipient = form.get("recipient", "").strip()
    subject = form.get("subject", "").strip() if channel == "email" else ""
    message = form.get("message", "").strip()
    uploads = [entry for entry in files.getlist("attachment") if entry.filename]

    if channel not in CHANNELS:
        raise ValueError("Выберите почту или Telegram.")
    if channel == "email":
        if not is_email(recipient):
            raise ValueError("Проверьте адрес электронной почты получателя.")
        if not subject or len(subject) > 200 or any(char in subject for char in "\r\n"):
            raise ValueError("Введите тему письма длиной до 200 символов в одну строку.")
    elif not re.fullmatch(r"(?:-?[1-9][0-9]{0,18}|@[A-Za-z0-9_]{5,32})", recipient):
        raise ValueError("Укажите числовой Chat ID или @имя канала Telegram.")

    if not message:
        raise ValueError("Введите текст сообщения.")
    if len(uploads) > 1:
        raise ValueError("Можно прикрепить один файл.")
    limit = (1024 if uploads else 4096) if channel == "telegram" else 20000
    if len(message) > limit:
        raise ValueError(f"Сократите текст до {limit} символов.")

    attachment = None
    if uploads:
        upload = uploads[0]
        filename = upload.filename.replace("\\", "/").rsplit("/", 1)[-1]
        filename = "".join(char for char in filename if char.isprintable()).strip()[:180]
        content = upload.stream.read(MAX_FILE_SIZE + 1)
        if not filename or not content:
            raise ValueError("Прикрепите файл с именем и содержимым.")
        if len(content) > MAX_FILE_SIZE:
            raise ValueError("Файл должен быть не больше 8 МБ.")
        attachment = Attachment(filename, content)
    return Notification(channel, recipient, subject, message, attachment)
