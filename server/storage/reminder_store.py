import json
import os
from datetime import datetime
from config import DATA_DIR

REMINDERS_FILE = os.path.join(DATA_DIR, "reminders.json")

class ReminderStore:
    def __init__(self):
        self.reminders = []
        self.next_id = 1
        self.on_change = None
        self.load()

    def load(self):
        if os.path.exists(REMINDERS_FILE):
            with open(REMINDERS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.reminders = data.get("reminders", [])
                self.next_id = data.get("next_id", 1)

    def save(self):
        with open(REMINDERS_FILE, "w", encoding="utf-8") as f:
            json.dump({"reminders": self.reminders, "next_id": self.next_id}, f, ensure_ascii=False, indent=2)

    def _notify(self, event_type, reminder=None):
        if self.on_change:
            self.on_change(event_type, reminder)

    def create(self, title, description="", scheduled_at=None, interval_seconds=None):
        if not scheduled_at:
            scheduled_at = datetime.now().isoformat()
        reminder = {
            "id": self.next_id,
            "title": title,
            "description": description,
            "scheduled_at": scheduled_at,
            "interval_seconds": interval_seconds,
            "last_fired_at": None,
            "fired_count": 0,
            "ack_by_client": False,
            "created_at": datetime.now().isoformat()
        }
        self.next_id += 1
        self.reminders.append(reminder)
        self.save()
        self._notify("created", reminder)
        return reminder

    def list(self, include_fired=False):
        if include_fired:
            return self.reminders
        return [r for r in self.reminders if r.get("last_fired_at") is None]

    def get(self, reminder_id):
        for r in self.reminders:
            if r.get("id") == reminder_id:
                return r
        return None

    def cancel(self, reminder_id):
        self.reminders = [r for r in self.reminders if r.get("id") != reminder_id]
        self.save()
        self._notify("cancelled", {"id": reminder_id})
        return {"id": reminder_id, "status": "cancelled"}

    def get_due(self, now=None):
        if now is None:
            now = datetime.now()
        result = []
        for r in self.reminders:
            if r.get("ack_by_client"):
                continue
            scheduled = r.get("scheduled_at")
            if not scheduled:
                continue
            try:
                sched_dt = datetime.fromisoformat(scheduled)
            except ValueError:
                continue
            last_fired = r.get("last_fired_at")
            if last_fired:
                try:
                    if datetime.fromisoformat(last_fired) >= sched_dt:
                        continue
                except ValueError:
                    pass
            if sched_dt <= now:
                result.append(r)
        return result

    def mark_fired(self, reminder_id, now=None):
        if now is None:
            now = datetime.now()
        r = self.get(reminder_id)
        if not r:
            return None
        r["last_fired_at"] = now.isoformat()
        r["fired_count"] = r.get("fired_count", 0) + 1
        # Если периодическое — перепланировать
        interval = r.get("interval_seconds")
        if interval:
            try:
                sched = datetime.fromisoformat(r["scheduled_at"])
                new_sched = sched.timestamp() + interval
                from datetime import timezone
                r["scheduled_at"] = datetime.fromtimestamp(new_sched, tz=timezone.utc).isoformat()
            except Exception:
                pass
        self.save()
        self._notify("fired", r)
        return r

    def ack(self, reminder_id):
        r = self.get(reminder_id)
        if not r:
            return None
        r["ack_by_client"] = True
        self.save()
        return r

    def get_pending(self):
        """Reminders которые сработали, но ещё не подтверждены клиентом."""
        return [r for r in self.reminders if r.get("last_fired_at") and not r.get("ack_by_client")]