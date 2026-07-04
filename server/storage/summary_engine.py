from datetime import datetime

class SummaryEngine:
    def __init__(self, task_store):
        self.task_store = task_store

    def summarize(self, period="today"):
        tasks = self.task_store.list(include_deleted=False)
        now = datetime.now()
        today_str = now.strftime("%Y-%m-%d")

        by_status = {}
        by_priority = {}
        overdue = 0
        today_tasks = 0
        next_due = None

        for t in tasks:
            status = t.get("status", "todo")
            by_status[status] = by_status.get(status, 0) + 1

            priority = t.get("priority", "medium")
            by_priority[priority] = by_priority.get(priority, 0) + 1

            # Просроченные (scheduled_date < today, status != done)
            sched_date = t.get("scheduled_date", "")
            if sched_date and sched_date < today_str and status not in ("done", "cancelled", "deleted"):
                overdue += 1

            # На сегодня
            if sched_date == today_str:
                today_tasks += 1

            # Следующий дедлайн
            if sched_date >= today_str and status not in ("done", "cancelled", "deleted"):
                if next_due is None or sched_date < next_due:
                    next_due = sched_date + "T" + (t.get("scheduled_time") or "23:59")

        result = {
            "total": len(tasks),
            "by_status": by_status,
            "overdue": overdue,
            "by_priority": by_priority,
            "today_tasks": today_tasks,
            "next_due": next_due,
            "period": period,
            "generated_at": now.isoformat()
        }
        return result

    def daily_report(self, date_str=None):
        if not date_str:
            date_str = datetime.now().strftime("%Y-%m-%d")
        tasks = self.task_store.list(include_deleted=False)
        day_tasks = [t for t in tasks if t.get("scheduled_date") == date_str]
        by_status = {}
        for t in day_tasks:
            s = t.get("status", "todo")
            by_status[s] = by_status.get(s, 0) + 1
        return {
            "date": date_str,
            "total": len(day_tasks),
            "by_status": by_status,
            "tasks": [
                {"id": t["id"], "title": t["title"], "status": t["status"],
                 "time": t.get("scheduled_time"), "priority": t.get("priority")}
                for t in day_tasks
            ]
        }