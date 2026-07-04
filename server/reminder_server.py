"""
Reminder MCP Server (:8082)
- Reminder CRUD (schedule_reminder/cancel_reminder/list_reminders)
- summarize_tasks, get_daily_report
- ScheduleManager for periodic checks
- SSE for real-time notifications
- Web UI: reminders list + summary + toast popups
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'core'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'storage'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'scheduler'))

import json, urllib.parse, asyncio
from datetime import datetime
from config import DATA_DIR
from reminder_store import ReminderStore
from summary_engine import SummaryEngine
from schedule_manager import ScheduleManager

# ─── Init ───
reminder_store = ReminderStore()
summary_engine = SummaryEngine(None)

# ─── SSE sessions ───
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

def notify_all(event_type, data=None):
    msg = json.dumps({"type": event_type, "data": data})
    for s in sessions[:]:
        try:
            s.queue.put_nowait(f"data: {msg}\n\n")
        except Exception:
            if s in sessions:
                sessions.remove(s)

# ─── ScheduleManager with SSE callback ───
schedule_mgr = ScheduleManager(reminder_store, summary_engine, notify_callback=notify_all)

# ─── Tool definitions ───
TOOLS = [
    {"name":"schedule_reminder","description":"Create a reminder","inputSchema":{"type":"object","properties":{"title":{"type":"string"},"description":{"type":"string"},"scheduled_at":{"type":"string","description":"ISO datetime"},"interval_seconds":{"type":"integer"}},"required":["title","scheduled_at"]}},
    {"name":"cancel_reminder","description":"Cancel a reminder","inputSchema":{"type":"object","properties":{"reminder_id":{"type":"integer"}},"required":["reminder_id"]}},
    {"name":"list_reminders","description":"List reminders","inputSchema":{"type":"object","properties":{"include_fired":{"type":"boolean"}}}},
    {"name":"summarize_tasks","description":"Reminder summary by period","inputSchema":{"type":"object","properties":{"period":{"type":"string","enum":["today","week","all"]}}}},
    {"name":"get_daily_report","description":"Daily report for a date","inputSchema":{"type":"object","properties":{"date":{"type":"string","description":"YYYY-MM-DD"}}}},
]

def execute_tool(name, args):
    if name == "schedule_reminder":
        return reminder_store.create(title=args.get("title",""), description=args.get("description",""),
            scheduled_at=args.get("scheduled_at"), interval_seconds=args.get("interval_seconds"))
    elif name == "cancel_reminder":
        return reminder_store.cancel(args.get("reminder_id"))
    elif name == "list_reminders":
        return reminder_store.list(include_fired=args.get("include_fired", False))
    elif name == "summarize_tasks":
        return summary_engine.summarize(period=args.get("period", "today"))
    elif name == "get_daily_report":
        return summary_engine.daily_report(date_str=args.get("date"))
    raise ValueError(f"Unknown tool: {name}")

def handle_mcp(request):
    method = request.get("method")
    rid = request.get("id")
    params = request.get("params",{})
    if method == "initialize":
        return {"jsonrpc":"2.0","id":rid,"result":{"protocolVersion":"2024-11-05","capabilities":{"tools":{}},"serverInfo":{"name":"reminder-server","version":"1.0.0"}}}
    if method == "notifications/initialized":
        return None
    if method == "tools/list":
        return {"jsonrpc":"2.0","id":rid,"result":{"tools":TOOLS}}
    if method == "tools/call":
        try:
            r = execute_tool(params.get("name"), params.get("arguments",{}))
            return {"jsonrpc":"2.0","id":rid,"result":{"content":[{"type":"text","text":json.dumps(r,ensure_ascii=False)}]}}
        except Exception as e:
            return {"jsonrpc":"2.0","id":rid,"error":{"code":-32601,"message":str(e)}}
    return {"jsonrpc":"2.0","id":rid,"error":{"code":-32601,"message":f"Method not found: {method}"}}

# ─── WEB UI with SSE + toast notifications ───
HTML_REMINDERS = """<!DOCTYPE html>
<html lang="ru">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>🔔 Reminder Server</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,sans-serif;background:#f5f5f5;color:#333;padding:20px}
h1{font-size:22px;margin-bottom:16px}
table{width:100%;border-collapse:collapse;background:#fff;border-radius:12px;box-shadow:0 2px 8px rgba(0,0,0,.08)}
th,td{padding:12px 16px;text-align:left;border-bottom:1px solid #eee}
th{background:#fafafa;color:#666}
.empty{text-align:center;padding:40px;color:#999}
.loading{text-align:center;padding:20px;color:#999}
button{padding:6px 14px;background:#007aff;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px;margin-bottom:12px}
.summary-card{background:#fff;border-radius:12px;padding:20px;box-shadow:0 2px 8px rgba(0,0,0,.08);margin-bottom:16px;line-height:1.8}
.toast{position:fixed;top:20px;left:50%;transform:translateX(-50%);background:#007aff;color:#fff;padding:14px 28px;border-radius:14px;font-size:16px;z-index:9999;box-shadow:0 6px 20px rgba(0,0,0,.25);transition:opacity .3s;max-width:90%;text-align:center;pointer-events:none}
</style>
</head>
<body>
<h1>🔔 Reminder Server (:8082)</h1>
<button onclick="loadSummary()">📊 Сводка</button>
<div id="summary"></div>
<div id="content"></div>
<script>
function requestNotifPerm(){if('Notification'in window&&Notification.permission==='default'){Notification.requestPermission()}}
function playBeep(){try{var a=new Audio('data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQAAAAA=');a.volume=.5;a.play()}catch(e){}}
function flashTitle(msg){if(document.hidden){var o=document.title;document.title='🔔 '+msg;setTimeout(function(){document.title=o},3000)}}
function showNotif(t,d){playBeep();flashTitle(t);if('Notification'in window&&Notification.permission==='granted'){try{new Notification('🔔 '+t,{body:d||''})}catch(e){}}
  var tt=document.createElement('div');tt.className='toast';tt.textContent='🔔 '+t;document.body.appendChild(tt);setTimeout(function(){tt.style.opacity='0';setTimeout(function(){tt.remove()},400)},3000)}
function onFirstClick(){document.removeEventListener('click',onFirstClick);if('Notification'in window&&Notification.permission==='default')Notification.requestPermission()}
document.addEventListener('click',onFirstClick);
var es=null;
function connectSSE(){if(es)es.close();es=new EventSource('/events');es.onmessage=function(e){try{var d=JSON.parse(e.data);if(d.type=='reminder_fired'&&d.data){showNotif(d.data.title||'Reminder!',d.data.description||'');}}catch(x){}};}
connectSSE();
async function load(){try{var r=await fetch('/api/reminders');var d=await r.json();render(d)}catch(e){document.getElementById('content').innerHTML='<div class="loading">Error: '+e.message+'</div>'}}
function render(list){var h='';if(!list||!list.length){h='<div class="empty">No reminders</div>';document.getElementById('content').innerHTML=h;return}
h='<table><tr><th>ID</th><th>Title</th><th>Scheduled</th><th>Fired</th></tr>'
for(var r of list){h+='<tr><td>'+r.id+'</td><td>'+(r.title||'')+'</td><td>'+(r.scheduled_at||'')+'</td><td>'+(r.last_fired_at||'-')+'</td></tr>'}
h+='</table>';document.getElementById('content').innerHTML=h}
async function loadSummary(){try{var r=await fetch('/api/summary');var d=await r.json();var h='<div class="summary-card"><b>Total:</b> '+d.total+' | <b>Fired:</b> '+d.fired+' | <b>Active:</b> '+d.active+'</div>';document.getElementById('summary').innerHTML=h}catch(e){}}
load();setInterval(load,10000)
</script>
</body></html>"""

# ─── HTTP handler ───
async def send_json(writer, data, status=200):
    body = json.dumps(data, ensure_ascii=False)
    body_bytes = body.encode("utf-8")
    status_text = {200:"OK",400:"Bad Request",404:"Not Found",500:"Internal Server Error"}
    resp = f"HTTP/1.1 {status} {status_text.get(status,'Unknown')}\r\nContent-Type: application/json\r\nContent-Length: {len(body_bytes)}\r\nAccess-Control-Allow-Origin: *\r\n\r\n"
    writer.write(resp.encode("utf-8") + body_bytes)
    await writer.drain()

async def send_html(writer, html):
    body_bytes = html.encode("utf-8")
    resp = f"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {len(body_bytes)}\r\n\r\n"
    writer.write(resp.encode("utf-8") + body_bytes)
    await writer.drain()

async def send_response(writer, status, data, ct="text/plain"):
    body_bytes = data.encode("utf-8") if isinstance(data, str) else data
    status_text = {200:"OK",202:"Accepted",404:"Not Found"}
    resp = f"HTTP/1.1 {status} {status_text.get(status,'Unknown')}\r\nContent-Type: {ct}\r\nContent-Length: {len(body_bytes)}\r\nAccess-Control-Allow-Origin: *\r\n\r\n"
    writer.write(resp.encode("utf-8") + (body_bytes if isinstance(data, bytes) else data.encode("utf-8")))
    await writer.drain()

async def handle_sse(writer):
    response = ("HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nCache-Control: no-cache\r\nConnection: keep-alive\r\nAccess-Control-Allow-Origin: *\r\n\r\n")
    writer.write(response.encode("utf-8"))
    await writer.drain()
    session = SseSession(writer)
    sessions.append(session)
    try:
        await session.run()
    finally:
        if session in sessions:
            sessions.remove(session)

async def handle_http(reader, writer):
    try:
        raw = await reader.readuntil(b"\r\n\r\n")
        lines = raw.decode("utf-8", errors="replace").split("\r\n")
        parts = lines[0].split(" ") if lines else [""]
        if len(parts) < 2:
            await send_response(writer, 400, "Bad Request")
            return
        method = parts[0]
        path = parts[1].split("?")[0]
        qp = {}
        if "?" in parts[1]:
            for p in parts[1].split("?",1)[1].split("&"):
                if "=" in p:
                    k,v = p.split("=",1)
                    qp[urllib.parse.unquote(k)] = urllib.parse.unquote(v)
        headers = {}
        for l in lines[1:]:
            if ": " in l:
                k,v = l.split(": ",1)
                headers[k.lower()] = v
        cl = int(headers.get("content-length", 0))
        body = b""
        if cl > 0:
            body = await reader.readexactly(cl)

        if method == "GET" and path == "/":
            await send_html(writer, HTML_REMINDERS)
        elif method == "GET" and path == "/events":
            await handle_sse(writer)
        elif method == "GET" and path == "/api/reminders":
            rlist = reminder_store.list(include_fired=True)
            await send_json(writer, rlist)
        elif method == "GET" and path == "/api/summary":
            all_r = reminder_store.list(include_fired=True)
            fired = sum(1 for r in all_r if r.get("last_fired_at"))
            s = {"total": len(all_r), "fired": fired, "active": len(all_r) - fired}
            await send_json(writer, s)
        elif method == "GET" and path == "/health":
            await send_json(writer, {"status":"ok"})
        elif method == "POST" and path.startswith("/mcp"):
            req = json.loads(body.decode("utf-8"))
            resp = handle_mcp(req)
            if resp is not None:
                await send_json(writer, resp)
            else:
                await send_response(writer, 202, "Accepted")
        else:
            await send_response(writer, 404, "Not Found")
    except Exception as e:
        try:
            await send_json(writer, {"error":str(e)}, 500)
        except: pass
    finally:
        try: writer.close()
        except: pass

async def main():
    host, port = "0.0.0.0", 8082
    print("=" * 50)
    print("   Reminder Server started on :8082")
    print("   http://localhost:8082/")
    print("=" * 50)
    schedule_mgr.start()  # Start periodic reminder checker
    server = await asyncio.start_server(handle_http, host, port)
    async with server:
        await server.serve_forever()

if __name__ == "__main__":
    asyncio.run(main())