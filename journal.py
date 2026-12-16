from collections import deque
from datetime import datetime
import json
import os
from pathlib import Path
from threading import Lock

from delivery import Result
from notification import Notification


class Journal:
    def __init__(self, path: Path):
        self.path = path
        self.lock = Lock()

    def prepare(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(self.path, os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o600)
        os.close(descriptor)

    def append(self, notification: Notification, result: Result) -> None:
        entry = {
            "time": datetime.now().astimezone().isoformat(timespec="seconds"),
            "channel": notification.channel,
            "recipient": notification.recipient,
            "status": result.status,
            "detail": result.detail,
        }
        line = json.dumps(entry, ensure_ascii=False) + "\n"
        with self.lock, self.path.open("a", encoding="utf-8") as file:
            file.write(line)

    def recent(self) -> list[dict]:
        try:
            with self.lock, self.path.open(encoding="utf-8", errors="replace") as file:
                lines = deque(file, maxlen=30)
        except FileNotFoundError:
            return []
        rows = []
        for line in reversed(lines):
            try:
                entry = json.loads(line)
                timestamp = datetime.fromisoformat(entry["time"])
                entry["display_time"] = timestamp.strftime("%d.%m.%Y %H:%M:%S")
                rows.append(entry)
            except (ValueError, KeyError, TypeError):
                continue
        return rows
