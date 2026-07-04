# План: Tool Chain Pipeline (search → summarize → saveToFile)

## Цель
Добавить 3 новых MCP-инструмента и композитный пайплайн, который запускает их цепочкой за 1 вызов.

Архитектура: **гибрид** — сервер сохраняет файл, Android получает ссылку и скачивает.

---

## 1. Изменения в Python server

### 1.1 `server/core/config.py`
Добавить:
```python
OUTPUT_DIR = os.path.join(SCRIPT_DIR, "outputs")
os.makedirs(OUTPUT_DIR, exist_ok=True)
```

### 1.2 `server/core/mcp_handler.py` — 3 новых инструмента

| Инструмент | Описание | Параметры |
|---|---|---|
| `search_tasks` | Поиск задач по тексту/статусу/дате | `query`, `status_filter`, `date_from`, `date_to` |
| `summarize_results` | Суммаризация списка задач | `tasks` (JSON-массив), `format` ("brief"/"detailed") |
| `save_to_file` | Сохранение данных в файл на сервере | `filename`, `content`, `format` ("json"/"text") |

### 1.3 `run_search_pipeline` — композитный инструмент

Запускает внутри `execute_tool`:
```
1. search_tasks(query, status_filter) → tasks[]
2. summarize_results(tasks) → { summary, by_status, ... }
3. save_to_file(filename, tasks + summary) → { path, size }
```
Возвращает:
```json
{
  "search": [ ... ],
  "summary": { ... },
  "saved_to": "/outputs/report_2026-06-29.json",
  "download_url": "http://server:8080/download?path=report_2026-06-29.json",
  "chain_status": "ok"
}
```

### 1.4 `server/main.py` — endpoint `/download`

```python
elif http_method == "GET" and path == "/download":
    filename = query_params.get("path", "")
    filepath = os.path.join(OUTPUT_DIR, os.path.basename(filename))  # защита от path traversal
    if os.path.exists(filepath):
        with open(filepath, "rb") as f:
            data = f.read()
        await send_response(writer, 200, data, "application/octet-stream")
    else:
        await send_response(writer, 404, "File not found")
```

---

## 2. Изменения в Android

### 2.1 `core/mcp/.../McpClient.kt` (minor)
- Ничего не менять — `McpClient` уже обрабатывает `tools/call` ответ
- Ответ приходит как `content[0].text` → JSON → данные пайплайна

### 2.2 `features/chat/...` — UI для отображения результата
- После вызова `run_search_pipeline` показать в чате:
  - "🔍 Найдено N задач"
  - "📊 Сводка: ..."
  - "💾 Файл сохранён: report.json" + кнопка "Download"

### 2.3 Кнопка "Download"
```kotlin
// HTTP GET на сервер
val url = "http://${serverHost}:8080/download?path=report.json"
// Скачать через DownloadManager или OkHttp
// Сохранить в Downloads
// Открыть Intent(Intent.ACTION_VIEW) с URI
```

---

## 3. Схема работы

```
[Android / Web UI]
      │
      │  tools/call { name: "run_search_pipeline", args: { query: "urgent" } }
      ▼
[Python MCP Server]
      │
      │  execute_tool("run_search_pipeline")
      │    ├── 1. search_tasks(query="urgent") → [task1, task2, ...]
      │    ├── 2. summarize_results(tasks) → { summary, by_status }
      │    └── 3. save_to_file(content) → { path, size }
      │
      ├── Файл: server/outputs/report_2026-06-29.json
      │
      └── Response: { search: [...], summary: {...}, download_url: "/download?path=..." }
            │
            ▼
      [Android получает JSON]
            │
            ├── Показывает в UI
            └── Пользователь нажимает "Download" → HTTP GET /download → файл скачивается
```

---

## 4. Файлы для изменения (итог)

| Файл | Что делаем |
|---|---|
| `server/core/config.py` | + OUTPUT_DIR |
| `server/core/mcp_handler.py` | + 4 функции: search_tasks, summarize_results, save_to_file, run_search_pipeline |
| `server/main.py` | + endpoint /download |
| Android `features/chat/...` | + UI для отображения результата + Download кнопка |

---

## 5. Проверка

1. Запустить сервер: `python server/main.py`
2. Вызвать `tools/call` с `run_search_pipeline` (из любого клиента — Android, curl, Postman)
3. Проверить что файл создан в `server/outputs/`
4. На Android: нажать Download → файл сохраняется на устройстве
5. Проверить что цепочка не рвётся если на одном из шагов ошибка (например нет задач по запросу)

---

## 6. Обработка ошибок в цепочке

```python
def run_search_pipeline(args, store, reminder_store, summary_engine):
    try:
        tasks = search_tasks_logic(args, store)
        summary = summarize_tasks_logic(tasks, args.get("format", "brief"))
        saved = save_to_file_logic(summary, args.get("filename"))
        return { "search": tasks, "summary": summary, "saved_to": saved, "chain_status": "ok" }
    except Exception as e:
        return { "search": [], "summary": {}, "saved_to": None, "chain_status": f"error: {str(e)}" }