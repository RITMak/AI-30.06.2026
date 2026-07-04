"""
Chat MCP Server (:8080)
- LLM chat (DeepSeek / OpenRouter)
- MCP proxy to Task Server (:8081) and Reminder Server (:8082)
- Web UI: chat + settings
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'core'))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'storage'))

import json, urllib.parse, urllib.request, asyncio
from datetime import datetime
from config import DATA_DIR
import inspect

# ─── RAG Agent ───
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
from rag_agent import ask_no_rag, ask_with_rag, ask_grade

# ─── RAG questions ───
QUESTIONS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_questions.json")
with open(QUESTIONS_FILE, "r", encoding="utf-8") as f:
    QUESTIONS_LIST = json.load(f)

# ─── Settings (chat only) ───
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
DEFAULT_SETTINGS = {"api_keys":{"DEEPSEEK":"","OPENROUTER":""},"provider":"openrouter","model":"","show_free_only":True}

def load_settings():
    s = {}
    if os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            s = json.load(f)
    r = dict(DEFAULT_SETTINGS)
    r.update(s)
    return r

def save_settings(s):
    with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)

settings = load_settings()
MAX_CHAT_HISTORY = 100
chat_history = []

# ─── MCP proxy → Task Server (:8081) and Reminder Server (:8082) ───
TASK_SERVER = "http://localhost:8081"
REMINDER_SERVER = "http://localhost:8082"

def proxy_tools_list():
    """Consolidate tools from Task + Reminder servers."""
    tools = []
    for url in [TASK_SERVER, REMINDER_SERVER]:
        try:
            req = urllib.request.Request(f"{url}/mcp", data=json.dumps({"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}).encode("utf-8"),
                headers={"Content-Type":"application/json"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                tools.extend(data.get("result",{}).get("tools",[]))
        except Exception as e:
            print(f"[ChatServer] proxy error {url}: {e}")
    return tools

def proxy_tool_call(name, args):
    """Proxy tool call to Task or Reminder server based on tool name."""
    task_tools = {"create","list","get","update","delete","hard_delete","search_tasks","save_to_file","run_search_pipeline"}
    reminder_tools = {"schedule_reminder","cancel_reminder","list_reminders","summarize_tasks","get_daily_report"}
    if name in task_tools:
        server = TASK_SERVER
    elif name in reminder_tools:
        server = REMINDER_SERVER
    else:
        return {"error": f"Unknown tool: {name}"}
    try:
        body = json.dumps({"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":name,"arguments":args}})
        req = urllib.request.Request(f"{server}/mcp", data=body.encode("utf-8"), headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data.get("result",{}).get("content",[])
        if content:
            return json.loads(content[0].get("text","{}"))
        return {"error":"no result"}
    except Exception as e:
        return {"error": str(e)}

# ─── LLM ───
def call_llm(messages, tools=None):
    provider = settings.get("provider", "deepseek")
    api_key = settings.get("api_keys",{}).get(provider.upper(), "")
    model = settings.get("model", "deepseek-chat")
    if not api_key:
        return {"error":"API key not configured. Add your key in Settings."}
    url = "https://api.deepseek.com/v1/chat/completions" if provider == "deepseek" else "https://openrouter.ai/api/v1/chat/completions"
    body = {"model": model, "messages": messages, "stream": False}
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    if provider == "openrouter":
        headers["HTTP-Referer"] = "http://localhost:8080"
    try:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return {"error": f"HTTP {e.code}: {e.read().decode('utf-8', errors='replace')[:200]}"}
    except Exception as e:
        return {"error": str(e)}

async def handle_chat(user_message):
    tools_list = proxy_tools_list()
    # Convert to OpenAI format
    openai_tools = [{"type":"function","function":{"name":t["name"],"description":t.get("description",""),"parameters":t.get("inputSchema",{})}} for t in tools_list]
    chat_history.append({"role":"user","text":user_message})
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M (%A)")
    messages = [
        {"role":"system","content":f"You are a task manager assistant. Current date and time: {now_str}. You have access to Task tools (create/update/list/delete/search tasks) and Reminder tools (schedule/cancel/list reminders). Use the tools to manage tasks and reminders. Confirm actions to the user. Keep responses short."},
        {"role":"user","content":user_message}
    ]
    resp = call_llm(messages, openai_tools)
    if "error" in resp:
        chat_history.append({"role":"bot","text":f"Error: {resp['error']}"})
        chat_history[:] = chat_history[-MAX_CHAT_HISTORY:]
        return resp["error"]
    msg = resp.get("choices",[{}])[0].get("message",{})
    while "tool_calls" in msg and msg["tool_calls"]:
        messages.append({"role":"assistant","content":msg.get("content") or "","tool_calls":msg["tool_calls"]})
        for tc in msg["tool_calls"]:
            fn = tc.get("function",{})
            name = fn.get("name","")
            try:
                args = json.loads(fn.get("arguments","{}"))
                result = proxy_tool_call(name, args)
                result_str = json.dumps(result, ensure_ascii=False)
            except Exception as e:
                result_str = f"Error: {str(e)}"
            messages.append({"role":"tool","tool_call_id":tc.get("id"),"content":result_str})
        resp = call_llm(messages, openai_tools)
        if "error" in resp:
            chat_history.append({"role":"bot","text":f"Error: {resp['error']}"})
            chat_history[:] = chat_history[-MAX_CHAT_HISTORY:]
            return resp["error"]
        msg = resp.get("choices",[{}])[0].get("message",{})
    reply = msg.get("content", "Done!")
    chat_history.append({"role":"bot","text":reply})
    chat_history[:] = chat_history[-MAX_CHAT_HISTORY:]
    return reply

# ─── WEB UI ───
HTML_CHAT = """<!DOCTYPE html>
<html lang="ru">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>💬 Chat Server</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,sans-serif;background:#f5f5f5;color:#333;padding:20px}
.tabs{display:flex;gap:4px;margin-bottom:20px}
.tab{padding:10px 24px;border:none;background:#fff;border-radius:8px;cursor:pointer;font-size:15px;box-shadow:0 2px 8px rgba(0,0,0,.08)}
.tab.active{background:#007aff;color:#fff}
.panel{display:none}.panel.active{display:block}
.chat-box{background:#fff;border-radius:12px;box-shadow:0 2px 8px rgba(0,0,0,.08);display:flex;flex-direction:column;height:70vh}
.chat-msgs{flex:1;overflow-y:auto;padding:20px}
.chat-input-wrap{display:flex;padding:12px;border-top:1px solid #eee;gap:8px}
.chat-input-wrap input{flex:1;padding:10px 16px;border:1px solid #ddd;border-radius:8px;font-size:14px}
.chat-input-wrap button{padding:10px 20px;background:#007aff;color:#fff;border:none;border-radius:8px;cursor:pointer;font-size:14px}
.msg{margin-bottom:16px;padding:12px 16px;border-radius:12px;max-width:80%;line-height:1.5}
.msg-user{background:#007aff;color:#fff;margin-left:auto}
.msg-bot{background:#f0f0f0;color:#333;margin-right:auto}
.card{background:#fff;border-radius:12px;padding:24px;box-shadow:0 2px 8px rgba(0,0,0,.08);max-width:600px;margin:0 auto}
.card label{display:block;font-weight:600;margin-top:16px;margin-bottom:6px;font-size:14px}
.card select,.card input{width:100%;padding:10px 12px;border:1px solid #ddd;border-radius:8px;font-size:14px}
.card button{margin-top:20px;padding:10px 24px;background:#007aff;color:#fff;border:none;border-radius:8px;cursor:pointer;font-size:15px}
</style>
</head>
<body>
<div class="tabs">
  <button class="tab active" onclick="switchTab('chat')">💬 Чат</button>
  <button class="tab" onclick="switchTab('rag')">📚 RAG</button>
  <button class="tab" onclick="switchTab('eval')">📊 Оценка</button>
  <button class="tab" onclick="switchTab('settings')">⚙️ Настройки</button>
</div>
<div id="panel-chat" class="panel active">
  <div class="chat-box">
    <div class="chat-msgs" id="chat-msgs">__MSGS__</div>
    <div class="chat-input-wrap">
      <input type="text" id="chat-input" placeholder="Напиши сообщение..." onkeydown="if(event.key=='Enter')sendMessage()">
      <button onclick="sendMessage()">Отправить</button>
    </div>
  </div>
</div>
<div id="panel-rag" class="panel">
  <div class="card">
    <h2>📚 RAG — проверка качества</h2>
    <label>Режим:</label>
    <select id="rag-mode" style="margin-bottom:12px">
      <option value="no_rag">Без RAG (прямой LLM)</option>
      <option value="with_rag">С RAG (поиск по документам)</option>
    </select>
    <label>Вопрос:</label>
    <input type="text" id="rag-input" placeholder="Напиши вопрос по загруженным документам..." onkeydown="if(event.key=='Enter')askRag()">
    <div class="inline" style="display:flex;gap:8px">
      <button onclick="askRag()">Спросить</button>
      <button class="secondary" onclick="compareRag()" style="background:#6c757d">Сравнить оба режима</button>
    </div>
    <div id="rag-result" class="status" style="margin-top:12px"></div>
    <div id="rag-compare" style="margin-top:12px"></div>
  </div>
</div>
<div id="panel-eval" class="panel">
  <div class="card" style="max-width:100%">
    <h2>📊 Оценка RAG — 10 контрольных вопросов</h2>
    <p style="margin-bottom:12px;color:#666">Прогоняет 10 вопросов по "Проект Этногенез" в обоих режимах и показывает таблицу сравнения.</p>
    <button onclick="runEval()" id="eval-btn">🚀 Запустить проверку по 10 вопросам</button>
    <div id="eval-status" style="margin-top:12px"></div>
    <div id="eval-results" style="margin-top:12px;overflow-x:auto"></div>
  </div>
</div>
<div id="panel-settings" class="panel">
  <div class="card">
    <h2>⚙️ Настройки</h2>

    <label>Провайдер</label>
    <select id="provider-select" onchange="onProviderChange()">
      <option value="deepseek">DeepSeek</option>
      <option value="openrouter">OpenRouter</option>
    </select>

    <label style="margin-top:16px">API ключ</label>
    <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
      <input type="password" id="api-key-input" placeholder="sk-..." style="flex:1">
      <button onclick="saveKey()" style="white-space:nowrap;margin:0">💾 Сохранить ключ</button>
    </div>
    <div id="key-status" style="font-size:14px;margin-top:4px"></div>

    <div id="model-section" style="display:none;margin-top:16px">
      <label>Модель</label>
      <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:6px">
        <label style="font-weight:400;margin:0;white-space:nowrap;display:flex;align-items:center;gap:4px">
          <input type="checkbox" id="show-free" checked> 🆓 Только бесплатные
        </label>
        <button onclick="loadModels()" style="white-space:nowrap;margin:0">🔄 Загрузить модели</button>
      </div>
      <select id="model-select" style="margin-bottom:6px">
        <option value="">--- выбери модель ---</option>
      </select>
      <div id="model-status-load" style="font-size:13px;margin-top:2px"></div>
      <button onclick="saveModel()" style="margin-top:8px">💾 Сохранить модель</button>
      <div id="model-status" style="font-size:14px;margin-top:4px"></div>
    </div>
  </div>
</div>
<style>.toast{position:fixed;top:20px;left:50%;transform:translateX(-50%);background:#007aff;color:#fff;padding:14px 28px;border-radius:14px;font-size:16px;z-index:9999;box-shadow:0 6px 20px rgba(0,0,0,.25);transition:opacity .3s;max-width:90%;text-align:center;pointer-events:none}</style>
<script src="/chat_ui.js"></script>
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
    resp = f"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {len(body_bytes)}\r\nCache-Control: no-cache, no-store, must-revalidate\r\nPragma: no-cache\r\nExpires: 0\r\n\r\n"
    writer.write(resp.encode("utf-8") + body_bytes)
    await writer.drain()

async def send_response(writer, status, data, ct="text/plain"):
    body_bytes = data.encode("utf-8") if isinstance(data, str) else data
    status_text = {200:"OK",404:"Not Found"}
    resp = f"HTTP/1.1 {status} {status_text.get(status,'Unknown')}\r\nContent-Type: {ct}\r\nContent-Length: {len(body_bytes)}\r\nAccess-Control-Allow-Origin: *\r\n\r\n"
    writer.write(resp.encode("utf-8") + (body_bytes if isinstance(data, bytes) else data.encode("utf-8")))
    await writer.drain()

async def handle_api_models(writer, params):
    provider = params.get("provider", settings.get("provider", "deepseek"))
    show_free_only = params.get("free_only", "false").lower() == "true"
    api_key = settings.get("api_keys",{}).get(provider.upper(), "")
    if not api_key:
        await send_json(writer, {"models":[],"error":"No API key"})
        return
    try:
        models = []
        models_url = ""
        if provider == "deepseek":
            models_url = "https://api.deepseek.com/v1/models"
        elif provider == "openrouter":
            models_url = "https://openrouter.ai/api/v1/models"
        if models_url:
            req = urllib.request.Request(models_url, headers={"Authorization":f"Bearer {api_key}"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for m in data.get("data",[]):
                if provider == "openrouter":
                    pricing = m.get("pricing",{})
                    is_free = float(pricing.get("prompt",1)) == 0 and float(pricing.get("completion",1)) == 0
                else:
                    is_free = False
                if show_free_only and not is_free:
                    continue
                models.append({"id":m["id"],"name":m.get("name",m["id"]),"free":is_free})
        await send_json(writer, {"models":models,"current":settings.get("model","")})
    except Exception as e:
        await send_json(writer, {"models":[],"error":str(e)})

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

        if method == "GET" and path == "/chat_ui.js":
            try:
                js_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web", "chat_ui.js")
                with open(js_file, "r", encoding="utf-8") as f:
                    js_content = f.read()
                body_bytes = js_content.encode("utf-8")
                resp = f"HTTP/1.1 200 OK\r\nContent-Type: application/javascript; charset=utf-8\r\nContent-Length: {len(body_bytes)}\r\nCache-Control: no-cache\r\n\r\n"
                writer.write(resp.encode("utf-8") + body_bytes)
                await writer.drain()
            except Exception as e:
                await send_json(writer, {"error": str(e)}, 500)
            return
        if method == "GET" and path == "/":
            # Render chat HTML with history
            msgs = ""
            for entry in chat_history[-50:]:
                role = 'msg-user' if entry['role'] == 'user' else 'msg-bot'
                txt = entry["text"].replace('&','&').replace('<','<').replace('>','>')
                msgs += f'<div class="msg {role}"><div>{txt}</div></div>'
            if not msgs:
                msgs = '<div class="msg msg-bot"><div>Привет! Я могу управлять задачами и напоминаниями. Напиши, что нужно сделать.</div></div>'
            await send_html(writer, HTML_CHAT.replace("__MSGS__", msgs))
        elif method == "GET" and path == "/health":
            await send_json(writer, {"status":"ok"})
        elif method == "GET" and path == "/api/models":
            await handle_api_models(writer, qp)
        elif method == "GET" and path == "/api/settings":
            await send_json(writer, settings)
        elif method == "POST" and path == "/api/settings":
            new_s = json.loads(body.decode("utf-8"))
            existing = settings.get("api_keys",{})
            new_keys = new_s.get("api_keys",{})
            for k in existing:
                if k not in new_keys or not new_keys[k]:
                    new_keys[k] = existing[k]
            new_s["api_keys"] = new_keys
            settings.update(new_s)
            save_settings(settings)
            await send_json(writer, {"status":"saved"})
        elif method == "POST" and path == "/chat":
            data = json.loads(body.decode("utf-8"))
            result = await handle_chat(data.get("message",""))
            await send_json(writer, {"response":result})
        elif method == "POST" and path == "/rag/ask":
            data = json.loads(body.decode("utf-8"))
            question = data.get("message", "")
            mode = data.get("mode", "no_rag")
            try:
                if mode == "with_rag":
                    result = ask_with_rag(question)
                else:
                    result = ask_no_rag(question)
            except Exception as e:
                result = {"response": f"Ошибка: {str(e)}"}
            await send_json(writer, result)
        elif method == "POST" and path == "/rag/grade":
            data = json.loads(body.decode("utf-8"))
            expected = data.get("expected", "")
            answer = data.get("answer", "")
            grade = ask_grade(expected, answer)
            await send_json(writer, {"grade": grade})
        elif method == "GET" and path == "/rag/questions":
            qs = [{"id": q["id"], "question": q["question"], "expected": q["expected"]} for q in QUESTIONS_LIST]
            await send_json(writer, {"questions": qs, "total": len(qs)})
        elif method == "POST" and path.startswith("/mcp"):
            req = json.loads(body.decode("utf-8"))
            m = req.get("method")
            rid = req.get("id")
            params = req.get("params",{})
            if m == "initialize":
                resp = {"jsonrpc":"2.0","id":rid,"result":{"protocolVersion":"2024-11-05","capabilities":{"tools":{}},"serverInfo":{"name":"chat-server","version":"1.0.0"}}}
            elif m == "notifications/initialized":
                resp = None
            elif m == "tools/list":
                tools = proxy_tools_list()
                resp = {"jsonrpc":"2.0","id":rid,"result":{"tools":tools}}
            elif m == "tools/call":
                r = proxy_tool_call(params.get("name"), params.get("arguments",{}))
                resp = {"jsonrpc":"2.0","id":rid,"result":{"content":[{"type":"text","text":json.dumps(r,ensure_ascii=False)}]}}
            else:
                resp = {"jsonrpc":"2.0","id":rid,"error":{"code":-32601,"message":f"Method not found: {m}"}}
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
    host, port = "0.0.0.0", 8080
    print("=" * 50)
    print("   Chat Server started on :8080")
    print("   http://localhost:8080/")
    print("=" * 50)
    print("   Proxying: Task Server (:8081) + Reminder Server (:8082)")
    server = await asyncio.start_server(handle_http, host, port)
    async with server:
        await server.serve_forever()

if __name__ == "__main__":
    asyncio.run(main())