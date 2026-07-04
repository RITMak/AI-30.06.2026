"""LLM API calls and chat handling."""
import json
import urllib.request
from datetime import datetime
from config import settings, chat_history, MAX_CHAT_HISTORY
from mcp_handler import get_tools_list, execute_tool

def get_api_key():
    provider = settings.get("provider", "deepseek").upper()
    return settings.get("api_keys", {}).get(provider, "")

def call_llm(messages, tools=None):
    provider = settings.get("provider", "deepseek")
    api_key = get_api_key()
    model = settings.get("model", "deepseek-chat")
    if not api_key:
        return {"error": "API key not configured. Add your key in Settings."}
    url = "https://api.deepseek.com/v1/chat/completions" if provider == "deepseek" else "https://openrouter.ai/api/v1/chat/completions"
    if provider not in ("deepseek", "openrouter"):
        return {"error": f"Unknown provider: {provider}"}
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
    except urllib.error.URLError as e:
        return {"error": f"Network error: {e.reason}"}
    except Exception as e:
        return {"error": str(e)}

def convert_mcp_to_openai_tools():
    result = []
    for t in get_tools_list():
        result.append({"type": "function", "function": {
            "name": t["name"], "description": t.get("description",""),
            "parameters": t.get("inputSchema",{})}})
    return result

async def handle_chat(user_message, store, reminder_store, summary_engine):
    tools = convert_mcp_to_openai_tools()
    chat_history.append({"role": "user", "text": user_message})
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M (%A)")
    messages = [
        {"role": "system", "content": f"You are a task manager assistant. Current date and time: {now_str}. Use the tools to manage tasks. Confirm actions to the user. Keep responses short. For today/tomorrow/yesterday/relative times use the current datetime."},
        {"role": "user", "content": user_message}
    ]
    resp = call_llm(messages, tools)
    if "error" in resp:
        chat_history.append({"role": "bot", "text": f"Error: {resp['error']}"})
        chat_history[:] = chat_history[-MAX_CHAT_HISTORY:]
        return resp["error"]
    msg = resp.get("choices",[{}])[0].get("message",{})
    while "tool_calls" in msg and msg["tool_calls"]:
        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": msg["tool_calls"]})
        for tc in msg["tool_calls"]:
            fn = tc.get("function",{})
            name = fn.get("name","")
            try:
                args = json.loads(fn.get("arguments","{}"))
                result = execute_tool(name, args, store, reminder_store, summary_engine)
                result_str = json.dumps(result, ensure_ascii=False)
            except Exception as e:
                result_str = f"Error: {str(e)}"
            messages.append({"role": "tool", "tool_call_id": tc.get("id"), "content": result_str})
        resp = call_llm(messages, tools)
        if "error" in resp:
            chat_history.append({"role": "bot", "text": f"Error: {resp['error']}"})
            chat_history[:] = chat_history[-MAX_CHAT_HISTORY:]
            return resp["error"]
        msg = resp.get("choices",[{}])[0].get("message",{})
    reply = msg.get("content", "Done!")
    chat_history.append({"role": "bot", "text": reply})
    chat_history[:] = chat_history[-MAX_CHAT_HISTORY:]
    return reply