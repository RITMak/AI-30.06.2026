"""
Task MCP Server (:8081)
- Task CRUD (create/list/get/update/delete/hard_delete)
- search_tasks, save_to_file, run_search_pipeline
- /download endpoint
- Web UI: tasks table
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'core'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'storage'))

import json, urllib.parse, asyncio
from datetime import datetime
from config import DATA_DIR, OUTPUT_DIR
from task_store import TaskStore

# ─── Init ───
store = TaskStore()

# ─── Helper functions ───
def search_tasks_logic(args):
    query = (args.get("query") or "").lower().strip()
    status_filter = args.get("status_filter")
    date_from = args.get("date_from")
    date_to = args.get("date_to")
    tasks = store.list(status_filter=None, include_deleted=False)
    if query:
        tasks = [t for t in tasks if query in t.get("title","").lower() or query in t.get("description","").lower()]
    if status_filter:
        tasks = [t for t in tasks if t.get("status") == status_filter]
    if date_from:
        tasks = [t for t in tasks if (t.get("scheduled_date") or "") >= date_from]
    if date_to:
        tasks = [t for t in tasks if (t.get("scheduled_date") or "") <= date_to]
    return tasks

def summarize_tasks_logic(tasks, fmt="brief"):
    now = datetime.now()
    today_str = now.strftime("%Y-%m-%d")
    by_status = {}
    overdue = 0
    today_count = 0
    for t in tasks:
        s = t.get("status", "todo")
        by_status[s] = by_status.get(s, 0) + 1
        sd = t.get("scheduled_date", "")
        if sd and sd < today_str and s not in ("done","cancelled","deleted"):
            overdue += 1
        if sd == today_str:
            today_count += 1
    if fmt == "brief":
        lines = [f"Total: {len(tasks)} tasks"]
        if by_status:
            lines.append("Status: " + ", ".join(f"{k}={v}" for k,v in sorted(by_status.items())))
        if overdue:
            lines.append(f"Overdue: {overdue}")
    else:
        lines = [f"=== Summary ({today_str}) ==="]
        lines.append(f"Total tasks: {len(tasks)}")
        lines.append(f"By status: {by_status}")
        lines.append(f"Overdue: {overdue}")
        lines.append(f"Today: {today_count}")
        if tasks:
            lines.append("--- Tasks ---")
            for t in tasks[:10]:
                lines.append(f"  #{t['id']} {t['title']} [{t['status']}] {t.get('priority','')}")
            if len(tasks) > 10:
                lines.append(f"  ... and {len(tasks)-10} more")
    return {"summary":"\n".join(lines),"total":len(tasks),"by_status":by_status,"overdue":overdue,"today":today_count,"format":fmt,"generated_at":now.isoformat()}

def save_to_file_logic(content_data, filename=None):
    if not filename:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"report_{ts}.json"
    if not filename.endswith(".json") and not filename.endswith(".txt"):
        filename += ".json"
    filepath = os.path.join(OUTPUT_DIR, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(content_data, f, ensure_ascii=False, indent=2)
    size = os.path.getsize(filepath)
    return {"path": f"/download?path={filename}", "filename": filename, "size": size}

def run_search_pipeline(args):
    try:
        tasks = search_tasks_logic(args)
        fmt = args.get("format", "brief")
        summary = summarize_tasks_logic(tasks, fmt)
        filename = args.get("filename")
        saved = save_to_file_logic({"search_tasks": tasks, "summary": summary}, filename)
        return {"search":tasks,"summary":summary,"saved_to":saved["path"],"chain_status":"ok"}
    except Exception as e:
        return {"search":[],"summary":{},"saved_to":None,"chain_status":f"error: {str(e)}"}

# ─── Tool definitions ───
TOOLS = [
    {"name":"create","description":"Create task with date","inputSchema":{"type":"object","properties":{"title":{"type":"string"},"description":{"type":"string"},"priority":{"type":"string","enum":["low","medium","high"]},"scheduled_date":{"type":"string","description":"YYYY-MM-DD"},"scheduled_time":{"type":"string","description":"HH:MM"}},"required":["title"]}},
    {"name":"list","description":"List tasks","inputSchema":{"type":"object","properties":{"status_filter":{"type":"string"},"include_deleted":{"type":"boolean"}}}},
    {"name":"get","description":"Get task by ID","inputSchema":{"type":"object","properties":{"task_id":{"type":"integer"}},"required":["task_id"]}},
    {"name":"update","description":"Update task","inputSchema":{"type":"object","properties":{"task_id":{"type":"integer"},"title":{"type":"string"},"description":{"type":"string"},"status":{"type":"string","enum":["todo","in_progress","done","cancelled"]},"priority":{"type":"string","enum":["low","medium","high"]},"scheduled_date":{"type":"string"},"scheduled_time":{"type":"string"}},"required":["task_id"]}},
    {"name":"delete","description":"Delete task (soft)","inputSchema":{"type":"object","properties":{"task_id":{"type":"integer"}},"required":["task_id"]}},
    {"name":"hard_delete","description":"Delete permanently","inputSchema":{"type":"object","properties":{"task_id":{"type":"integer"}},"required":["task_id"]}},
    {"name":"search_tasks","description":"Search tasks by text/status/date","inputSchema":{"type":"object","properties":{"query":{"type":"string"},"status_filter":{"type":"string"},"date_from":{"type":"string"},"date_to":{"type":"string"}}}},
    {"name":"save_to_file","description":"Save data to file on server","inputSchema":{"type":"object","properties":{"filename":{"type":"string"},"content":{"type":"object"},"format":{"type":"string","enum":["json","text"]}},"required":["content"]}},
    {"name":"run_search_pipeline","description":"Chain: search -> summarize -> saveToFile","inputSchema":{"type":"object","properties":{"query":{"type":"string"},"status_filter":{"type":"string"},"date_from":{"type":"string"},"date_to":{"type":"string"},"format":{"type":"string","enum":["brief","detailed"]},"filename":{"type":"string"}}}},
]

def execute_tool(name, args):
    if name == "create":
        return store.create(title=args.get("title",""), description=args.get("description",""),
            priority=args.get("priority","medium"), scheduled_date=args.get("scheduled_date"),
            scheduled_time=args.get("scheduled_time"))
    elif name == "list":
        return store.list(status_filter=args.get("status_filter"), include_deleted=args.get("include_deleted", False))
    elif name == "get":
        return store.get(args.get("task_id"))
    elif name == "update":
        return store.update(task_id=args.get("task_id"), title=args.get("title"),
            description=args.get("description"), status=args.get("status"),
            priority=args.get("priority"), scheduled_date=args.get("scheduled_date"),
            scheduled_time=args.get("scheduled_time"))
    elif name == "delete":
        return store.delete(args.get("task_id"))
    elif name == "hard_delete":
        return store.hard_delete(args.get("task_id"))
    elif name == "search_tasks":
        return search_tasks_logic(args)
    elif name == "save_to_file":
        return save_to_file_logic(args.get("content",{}), args.get("filename"))
    elif name == "run_search_pipeline":
        return run_search_pipeline(args)
    raise ValueError(f"Unknown tool: {name}")

def handle_mcp(request):
    method = request.get("method")
    rid = request.get("id")
    params = request.get("params",{})
    if method == "initialize":
        return {"jsonrpc":"2.0","id":rid,"result":{"protocolVersion":"2024-11-05","capabilities":{"tools":{}},"serverInfo":{"name":"task-server","version":"1.0.0"}}}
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

# ─── WEB UI ───
HTML_TASKS = """<!DOCTYPE html>
<html lang="ru">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>📋 Task Server</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,sans-serif;background:#f5f5f5;color:#333;padding:20px}
h1{font-size:22px;margin-bottom:16px}
table{width:100%;border-collapse:collapse;background:#fff;border-radius:12px;box-shadow:0 2px 8px rgba(0,0,0,.08)}
th,td{padding:12px 16px;text-align:left;border-bottom:1px solid #eee}
th{background:#fafafa;color:#666}
.status{padding:4px 10px;border-radius:20px;font-size:12px;font-weight:600}
.status-todo{background:#fff3cd;color:#856404}
.status-in_progress{background:#cce5ff;color:#004085}
.status-done{background:#d4edda;color:#155724}
.status-cancelled{background:#f8d7da;color:#721c24}
.empty{text-align:center;padding:40px;color:#999}
.loading{text-align:center;padding:20px;color:#999}
button{padding:6px 14px;background:#007aff;color:#fff;border:none;border-radius:6px;cursor:pointer;font-size:13px}
</style>
</head>
<body>
<h1>📋 Task Server (:8081)</h1>
<div id="content"></div>
<style>.toast{position:fixed;top:20px;left:50%;transform:translateX(-50%);background:#007aff;color:#fff;padding:14px 28px;border-radius:14px;font-size:16px;z-index:9999;box-shadow:0 6px 20px rgba(0,0,0,.25);transition:opacity .3s;max-width:90%;text-align:center;pointer-events:none}</style>
<script>
function requestNotifPerm(){if('Notification'in window&&Notification.permission==='default'){Notification.requestPermission()}}
function playBeep(){try{var a=new Audio('data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQAAAAA=');a.volume=.5;a.play()}catch(e){}}
function showNotif(t,d){playBeep();if('Notification'in window&&Notification.permission==='granted'){try{new Notification('🔔 '+t,{body:d||''})}catch(e){}}
  var tt=document.createElement('div');tt.className='toast';tt.textContent='🔔 '+t;document.body.appendChild(tt);setTimeout(function(){tt.style.opacity='0';setTimeout(function(){tt.remove()},400)},3000)}
function onFirstClick(){document.removeEventListener('click',onFirstClick);if('Notification'in window&&Notification.permission==='default')Notification.requestPermission()}
document.addEventListener('click',onFirstClick);
var es=new EventSource('http://localhost:8082/events');es.onmessage=function(e){try{var d=JSON.parse(e.data);if(d.type=='reminder_fired'&&d.data){showNotif(d.data.title||'Reminder!',d.data.description||'');}}catch(x){}};
async function load(){try{var r=await fetch('/api/tasks');var d=await r.json();render(d)}catch(e){document.getElementById('content').innerHTML='<div class="loading">Error: '+e.message+'</div>'}}
function render(tasks){var h='';if(!tasks||!tasks.length){h='<div class="empty">No tasks</div>';document.getElementById('content').innerHTML=h;return}
h='<table><tr><th>ID</th><th>Title</th><th>Date</th><th>Time</th><th>Status</th><th>Priority</th></tr>'
for(var t of tasks){h+='<tr><td>'+t.id+'</td><td>'+(t.title||'')+'</td><td>'+(t.scheduled_date||'')+'</td><td>'+(t.scheduled_time||'all-day')+'</td><td><span class="status status-'+t.status+'">'+t.status+'</span></td><td>'+t.priority+'</td></tr>'}
h+='</table>';document.getElementById('content').innerHTML=h}
load();setInterval(load,5000)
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

async def send_response(writer, status, data, ct="application/octet-stream"):
    body_bytes = data.encode("utf-8") if isinstance(data, str) else data
    status_text = {200:"OK",404:"Not Found"}
    resp = f"HTTP/1.1 {status} {status_text.get(status,'Unknown')}\r\nContent-Type: {ct}\r\nContent-Length: {len(body_bytes)}\r\nAccess-Control-Allow-Origin: *\r\n\r\n"
    writer.write(resp.encode("utf-8") + (body_bytes if isinstance(data, bytes) else data.encode("utf-8")))
    await writer.drain()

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
            await send_html(writer, HTML_TASKS)
        elif method == "GET" and path == "/api/tasks":
            tasks = store.list(include_deleted=False)
            await send_json(writer, tasks)
        elif method == "GET" and path == "/health":
            await send_json(writer, {"status":"ok"})
        elif method == "GET" and path == "/download":
            fn = qp.get("path","")
            fp = os.path.join(OUTPUT_DIR, os.path.basename(fn))
            if os.path.exists(fp):
                with open(fp, "rb") as f:
                    data = f.read()
                await send_response(writer, 200, data, "application/octet-stream")
            else:
                await send_response(writer, 404, "File not found")
        elif method == "POST" and path.startswith("/mcp"):
            req = json.loads(body.decode("utf-8"))
            resp = handle_mcp(req)
            if resp is not None:
                await send_json(writer, resp)
            else:
                await send_response(writer, 202, "Accepted", "text/plain")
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
    host, port = "0.0.0.0", 8081
    print("=" * 50)
    print("   Task Server started on :8081")
    print("   http://localhost:8081/")
    print("=" * 50)
    server = await asyncio.start_server(handle_http, host, port)
    async with server:
        await server.serve_forever()

if __name__ == "__main__":
    asyncio.run(main())
