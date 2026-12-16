from dataclasses import dataclass
from pathlib import Path
import tomllib


@dataclass(frozen=True)
class MailSettings:
    host: str = ""
    port: int = 587
    security: str = "starttls"
    sender: str = ""
    username: str = ""
    password: str = ""


@dataclass(frozen=True)
class TelegramSettings:
    token: str = ""
    api_url: str = "https://api.telegram.org"


@dataclass(frozen=True)
class Settings:
    mode: str = "demo"
    timeout: int = 15
    smtp: MailSettings = MailSettings()
    telegram: TelegramSettings = TelegramSettings()


def load_settings(path: Path, *, required: bool = False) -> Settings:
    try:
        with path.open("rb") as file:
            data = tomllib.load(file)
    except FileNotFoundError:
        if required:
            raise ValueError(f"Файл настроек не найден: {path}") from None
        return Settings()
    except tomllib.TOMLDecodeError:
        raise ValueError(f"Проверьте синтаксис файла настроек: {path}") from None

    try:
        settings = Settings(
            mode=data.get("mode", "demo"),
            timeout=data.get("timeout", 15),
            smtp=MailSettings(**data.get("smtp", {})),
            telegram=TelegramSettings(**data.get("telegram", {})),
        )
    except TypeError:
        raise ValueError("Проверьте названия полей в разделах smtp и telegram.") from None

    if settings.mode not in ("demo", "live"):
        raise ValueError("Укажите для mode значение demo или live.")
    if type(settings.timeout) is not int or settings.timeout <= 0:
        raise ValueError("Параметр timeout должен быть целым положительным числом.")

    smtp = settings.smtp
    if type(smtp.port) is not int or not 1 <= smtp.port <= 65535:
        raise ValueError("Порт SMTP должен быть числом от 1 до 65535.")
    if smtp.security not in ("starttls", "ssl", "none"):
        raise ValueError("Укажите для smtp.security значение starttls, ssl или none.")
    strings = (smtp.host, smtp.sender, smtp.username, smtp.password,
               settings.telegram.token, settings.telegram.api_url)
    if any(not isinstance(value, str) for value in strings):
        raise ValueError("Адреса, логин, пароль и токен должны быть строками в кавычках.")
    return settings
