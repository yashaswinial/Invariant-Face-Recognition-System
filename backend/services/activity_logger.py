
import json
import threading
from datetime import datetime
from pathlib import Path


class ActivityLogger:
    def __init__(self):
        self.data_dir = (
            Path(__file__).resolve().parent.parent / "data"
        )
        self.data_dir.mkdir(parents=True, exist_ok=True)

        self.log_path = self.data_dir / "activity_log.json"
        self.lock = threading.Lock()

        # Avoid recording the same face on every camera frame.
        self.last_event = {}
        self.cooldown_seconds = 10

    def _load_events(self):
        if not self.log_path.exists():
            return []

        try:
            with open(self.log_path, "r", encoding="utf-8") as file:
                data = json.load(file)

            return data if isinstance(data, list) else []
        except (json.JSONDecodeError, OSError):
            return []

    def record_event(self, name, similarity):
        now = datetime.now()
        result = (
            "Recognized"
            if name != "Unknown"
            else "Unknown"
        )

        event_key = (name, result)
        previous_time = self.last_event.get(event_key)

        with self.lock:
            if previous_time is not None:
                elapsed = (now - previous_time).total_seconds()

                if elapsed < self.cooldown_seconds:
                    return

            events = self._load_events()

            events.append({
                "time": now.isoformat(timespec="seconds"),
                "name": name,
                "result": result,
                "similarity": round(float(similarity), 4)
            })

            with open(self.log_path, "w", encoding="utf-8") as file:
                json.dump(events, file, indent=4)

            self.last_event[event_key] = now

    def get_dashboard_stats(self, registered_count):
        with self.lock:
            events = self._load_events()

        today = datetime.now().date().isoformat()

        today_events = [
            event for event in events
            if str(event.get("time", "")).startswith(today)
        ]

        successful = sum(
            1 for event in events
            if event.get("result") == "Recognized"
        )

        unknown = sum(
            1 for event in events
            if event.get("result") == "Unknown"
        )

        return {
            "registeredPeople": registered_count,
            "successfulRecognitions": successful,
            "unknownAttempts": unknown,
            "todayActivity": len(today_events),
            "recentActivity": list(reversed(events[-10:]))
        }


activity_logger = ActivityLogger()
