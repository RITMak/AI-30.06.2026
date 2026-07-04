import asyncio
from datetime import datetime

class ScheduleManager:
    def __init__(self, reminder_store, summary_engine=None, notify_callback=None):
        self.reminder_store = reminder_store
        self.summary_engine = summary_engine
        self.notify_callback = notify_callback  # SSE notify_all
        self._task = None
        self._running = False

    def start(self):
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._loop())

    def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()

    async def _loop(self):
        while self._running:
            try:
                now = datetime.now()
                due = self.reminder_store.get_due(now)
                for r in due:
                    # Пометить как сработавшее
                    fired = self.reminder_store.mark_fired(r["id"], now)
                    if fired:
                        # SSE-уведомление
                        if self.notify_callback:
                            self.notify_callback("reminder_fired", fired)
                        # Если это summarize — генерируем сводку
                        if r.get("interval_seconds") and self.summary_engine:
                            summary = self.summary_engine.summarize()
                            if self.notify_callback:
                                self.notify_callback("summary_ready", summary)
            except Exception as e:
                print(f"[ScheduleManager] error: {e}")
            await asyncio.sleep(10)