import json
import os
from datetime import datetime

from config import DATA_DIR
TASKS_FILE = os.path.join(DATA_DIR, "tasks.json")

class TaskStore:
    def __init__(self):
        self.tasks = []
        self.next_id = 1
        self.on_change = None  # callback for SSE notifications
        self.load()

    def load(self):
        if os.path.exists(TASKS_FILE):
            with open(TASKS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.tasks = data.get("tasks", [])
                self.next_id = data.get("next_id", 1)

    def save(self):
        with open(TASKS_FILE, "w", encoding="utf-8") as f:
            json.dump({"tasks": self.tasks, "next_id": self.next_id}, f, ensure_ascii=False, indent=2)

    def _notify(self, event_type, task=None):
        if self.on_change:
            self.on_change(event_type, task)

    def _add_changelog(self, task, field, old_val, new_val):
        if "changelog" not in task:
            task["changelog"] = []
        task["changelog"].append({
            "field": field,
            "old": str(old_val) if old_val is not None else "",
            "new": str(new_val) if new_val is not None else "",
            "at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })

    def create(self, title, description="", priority="medium", scheduled_date=None, scheduled_time=None):
        if not scheduled_date:
            scheduled_date = datetime.now().strftime("%Y-%m-%d")
        task = {
            "id": self.next_id,
            "title": title,
            "description": description,
            "priority": priority,
            "status": "todo",
            "scheduled_date": scheduled_date,
            "scheduled_time": scheduled_time,  # None = "весь день"
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "changelog": []
        }
        self.next_id += 1
        self.tasks.append(task)
        self.save()
        self._notify("created", task)
        return task

    def list(self, status_filter=None, include_deleted=False):
        result = self.tasks
        if not include_deleted:
            result = [t for t in result if t.get("status") != "deleted"]
        if status_filter:
            result = [t for t in result if t.get("status") == status_filter]
        def sort_key(t):
            d = t.get("scheduled_date", "")
            tm = t.get("scheduled_time") or "99:99"  # без времени — внизу дня
            return (d, tm, t.get("id", 0))
        return sorted(result, key=sort_key)

    def get_server_time(self):
        return datetime.now().isoformat()

    def get(self, task_id):
        for t in self.tasks:
            if t.get("id") == task_id:
                return t
        return None

    def update(self, task_id, title=None, description=None, status=None, priority=None, scheduled_date=None, scheduled_time=None):
        task = self.get(task_id)
        if not task:
            return None
        if title is not None and title != task.get("title"):
            self._add_changelog(task, "title", task.get("title"), title)
            task["title"] = title
        if description is not None and description != task.get("description"):
            self._add_changelog(task, "description", task.get("description"), description)
            task["description"] = description
        if priority is not None and priority != task.get("priority"):
            self._add_changelog(task, "priority", task.get("priority"), priority)
            task["priority"] = priority
        if scheduled_date is not None and scheduled_date != task.get("scheduled_date"):
            self._add_changelog(task, "scheduled_date", task.get("scheduled_date"), scheduled_date)
            task["scheduled_date"] = scheduled_date
        if scheduled_time is not None and scheduled_time != task.get("scheduled_time"):
            self._add_changelog(task, "scheduled_time", task.get("scheduled_time"), scheduled_time)
            task["scheduled_time"] = scheduled_time
        if status is not None and status != task.get("status"):
            old_status = task.get("status")
            task["status"] = status
            task["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self._add_changelog(task, "status", old_status, status)
        self.save()
        self._notify("updated", task)
        return task

    def delete(self, task_id):
        task = self.get(task_id)
        if not task:
            return None
        old_status = task.get("status")
        task["status"] = "deleted"
        task["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self._add_changelog(task, "status", old_status, "deleted")
        self.save()
        self._notify("deleted", task)
        return task

    def hard_delete(self, task_id):
        task = self.get(task_id)
        if not task:
            return None
        self.tasks = [t for t in self.tasks if t.get("id") != task_id]
        self.save()
        self._notify("hard_deleted", {"id": task_id})
        return {"id": task_id, "status": "hard_deleted"}
