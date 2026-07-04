"""
RAG Agent — два режима: без RAG (прямой LLM) и с RAG (поиск чанков + LLM)
Читает settings.json чата — та же модель, что в chat_server.
"""
import sys
import os
import json
import urllib.request
import urllib.parse

# ── пути ──
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

SETTINGS_FILE = os.path.join(SCRIPT_DIR, "data", "settings.json")
EMBED_SERVER_URL = "http://localhost:9090"

# ── читаем настройки LLM из чата ──
def _load_settings():
    s = {}
    if os.path.exists(SETTINGS_FILE):
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            s = json.load(f)
    return s


def _call_llm(messages):
    """Прямой вызов LLM (DeepSeek / OpenRouter) — копия логики из chat_server."""
    s = _load_settings()
    provider = s.get("provider", "deepseek")
    api_key = s.get("api_keys", {}).get(provider.upper(), "")
    model = s.get("model", "deepseek-chat")

    if not api_key:
        return {"error": "API key not configured. Set it in Chat Settings."}

    if provider == "deepseek":
        url = "https://api.deepseek.com/v1/chat/completions"
    elif provider == "openrouter":
        url = "https://openrouter.ai/api/v1/chat/completions"
    else:
        return {"error": f"Unknown provider: {provider}"}

    body = {"model": model, "messages": messages, "stream": False}
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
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


def _search_faiss(query, strategy="fixed_size", top_k=5):
    """Поиск чанков через embed_server."""
    try:
        q = urllib.parse.quote(query)
        url = f"{EMBED_SERVER_URL}/search?q={q}&strategy={strategy}&top_k={top_k}"
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data.get("results", [])
    except Exception as e:
        return []


# ══════════════════════════════════════════
#  ПУБЛИЧНЫЙ API
# ══════════════════════════════════════════

def ask_no_rag(question):
    """
    Режим БЕЗ RAG — просто вопрос к LLM.
    Возвращает: {response: str}
    """
    messages = [
        {"role": "system", "content": "Ты — полезный ассистент. Отвечай на вопросы по существу, кратко."},
        {"role": "user", "content": question},
    ]
    resp = _call_llm(messages)
    if "error" in resp:
        return {"response": f"Ошибка: {resp['error']}"}
    reply = resp.get("choices", [{}])[0].get("message", {}).get("content", "")
    return {"response": reply}


def ask_with_rag(question):
    """
    Режим С RAG — поиск чанков → контекст → LLM.
    Возвращает: {response: str, sources: [...]}
    """
    # 1. Поиск по FAISS (через embed_server)
    results = _search_faiss(question, strategy="fixed_size", top_k=5)
    if not results:
        # fallback: поищем по structure
        results = _search_faiss(question, strategy="structure", top_k=5)

    # 3. Собираем контекст (включая источник)
    context_parts = []
    sources = []
    seen_sources = set()
    for r in results:
        text = r.get("text", "").strip()
        src = r.get("source", "")
        section = r.get("section", "")
        if src:
            header = f"[Источник: {src}]"
            if section:
                header += f" / {section}"
            if text:
                context_parts.append(f"{header}\n{text}")
            else:
                context_parts.append(f"{header} — (текст не доступен, только название файла)")
        elif text:
            context_parts.append(text)
        if src and src not in seen_sources:
            seen_sources.add(src)
            sources.append(src)

    context = "\n\n---\n\n".join(context_parts) if context_parts else ""

    # 4. Если контекст пуст — просто спрашиваем LLM без него
    if not context:
        return ask_no_rag(question)

    # 5. Prompt с контекстом
    prompt = (
        f"Ниже — фрагменты документов (каждый с указанием источника). "
        f"Ответь на вопрос, используя информацию из этих фрагментов в первую очередь. "
        f"Название файла-источника — часть контекста. "
        f"Если фрагментов недостаточно для полного ответа — дополни ответ своими знаниями. "
        f"Не выдумывай факты, которых нет ни в контексте, ни в твоих знаниях.\n\n"
        f"Контекст:\n{context}\n\n"
        f"Вопрос:\n{question}"
    )

    messages = [
        {"role": "system", "content": "Ты — полезный ассистент. Отвечай на основе предоставленного контекста."},
        {"role": "user", "content": prompt},
    ]

    resp = _call_llm(messages)
    if "error" in resp:
        return {"response": f"Ошибка: {resp['error']}", "sources": sources}
    reply = resp.get("choices", [{}])[0].get("message", {}).get("content", "")

    return {"response": reply, "sources": sources}


def ask_grade(expected, answer):
    """
    LLM-ассессор: оценивает, насколько answer соответствует expected.
    Возвращает: exact / partial / miss
    """
    prompt = (
        f"Оцени, насколько ответ соответствует ожиданию. "
        f"Не обращай внимания на падежи, скобки, пунктуацию, лишние детали. "
        f"Ожидалось: {expected}\n"
        f"Получено: {answer}\n\n"
        f"Ответь только одним словом: exact / partial / miss\n"
        f"exact — ответ полностью верный (содержит суть ожидаемого, возможны перефразировки)\n"
        f"partial — частично верный\n"
        f"miss — неверный"
    )
    messages = [
        {"role": "system", "content": "Ты — строгий, но справедливый оценщик ответов. Отвечай только одним словом."},
        {"role": "user", "content": prompt},
    ]
    resp = _call_llm(messages)
    if "error" in resp:
        return "miss"
    reply = resp.get("choices", [{}])[0].get("message", {}).get("content", "").strip().lower()
    if "exact" in reply:
        return "exact"
    if "partial" in reply:
        return "partial"
    return "miss"
