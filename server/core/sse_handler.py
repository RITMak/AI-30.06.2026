"""SSE session management and event broadcasting."""
import json
import asyncio
import uuid
from task_store import TaskStore

sessions = []

class SseSession:
    def __init__(self, writer):
        self.writer = writer
        self.queue = asyncio.Queue()
    async def run(self):
        try:
            while True:
                msg = await self.queue.get()
                self.writer.write(msg.encode("utf-8"))
                await self.writer.drain()
        except (ConnectionResetError, BrokenPipeError):
            pass

def notify_all(event_type, task=None):
    msg = json.dumps({"type": event_type, "task": task})
    for s in sessions[:]:
        try:
            s.queue.put_nowait(f"data: {msg}\n\n")
        except Exception:
            if s in sessions:
                sessions.remove(s)

async def handle_sse(writer, store):
    response = ("HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nCache-Control: no-cache\r\nConnection: keep-alive\r\nAccess-Control-Allow-Origin: *\r\n\r\n")
    writer.write(response.encode("utf-8"))
    await writer.drain()
    tasks = store.list(include_deleted=False)
    now_iso = store.get_server_time()
    writer.write(f"data: {json.dumps({'type':'init','tasks':tasks,'server_time':now_iso})}\n\n".encode("utf-8"))
    await writer.drain()
    session = SseSession(writer)
    sessions.append(session)
    try:
        await session.run()
    finally:
        if session in sessions:
            sessions.remove(session)