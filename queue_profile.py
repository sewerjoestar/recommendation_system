"""Сохранение профиля и действий пользователя."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4


class Profile:
    def __init__(self, path: Path):
        self.path = path
        if path.exists():
            self.data = json.loads(path.read_text(encoding="utf-8"))
        else:
            self.data = {"version": 1, "favorites": [], "queue": None, "events": []}
        if not isinstance(self.data, dict) or self.data.get("version") != 1:
            raise ValueError("Неизвестный формат профиля.")
        for key in ("favorites", "events", "queue"):
            if key not in self.data:
                raise ValueError("В файле профиля отсутствуют обязательные поля.")
        # Совместимость с профилями старой версии.
        if self.data.pop("min_year", None):
            self.data["queue"] = None

    @property
    def favorites(self):
        return self.data["favorites"]

    @property
    def excluded(self):
        return {event["appid"] for event in self.data["events"]}

    @property
    def saved(self):
        return [e["appid"] for e in self.data["events"] if e["action"] == "interested"]

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", delete=False, dir=self.path.parent) as file:
                temporary = Path(file.name)
                json.dump(self.data, file, ensure_ascii=False, indent=2)
                file.write("\n")
            os.replace(temporary, self.path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def configure(self, favorites):
        if self.favorites != favorites:
            self.data["favorites"] = favorites
            self.data["queue"] = None
            self.save()

    def start(self, recommendations):
        if self.current is not None:
            raise ValueError("Сначала закончи текущую очередь или измени любимые игры.")
        self.data["queue"] = {"id": uuid4().hex, "items": list(recommendations), "position": 0}
        self.save()

    @property
    def current(self):
        queue = self.data["queue"]
        if queue is None or queue["position"] >= len(queue["items"]):
            return None
        return queue["items"][queue["position"]]

    def react(self, action):
        if action not in {"interested", "ignore", "skip"} or self.current is None:
            raise ValueError("Неверное действие для текущей игры.")
        queue = self.data["queue"]
        self.data["events"].append({
            "queue_id": queue["id"],
            "position": queue["position"] + 1,
            "appid": self.current,
            "action": action,
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        })
        queue["position"] += 1
        self.save()
