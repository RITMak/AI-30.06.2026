# План MCP — Вариант A (Python на ПК)

## Цель
Разобраться с MCP (Model Context Protocol):
- написать минимальный MCP-сервер (pure Python, без SDK)
- написать MCP-клиент (pure Python, без SDK)
- клиент подключается к серверу и получает список инструментов

## Файлы

Все файлы находятся в корне проекта:
- `mcp_server.py` — MCP-сервер
- `mcp_client.py` — MCP-клиент
- `plan-mcp-1.md` — этот файл

## Как запустить

```bash
# Из PowerShell:
py mcp_client.py

# Если проблемы с кодировкой:
$env:PYTHONIOENCODING="utf-8"; py mcp_client.py
```

## Что происходит под капотом

### 1. Клиент запускает сервер
```
mcp_client.py запускает mcp_server.py как дочерний процесс
через subprocess.Popen, общение через stdin/stdout pipe
```

### 2. Initialize handshake
Клиент -> Сервер:
```json
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{
  "protocolVersion":"2024-11-05",
  "capabilities":{},
  "clientInfo":{"name":"demo-client","version":"1.0.0"}
}}
```
Сервер -> Клиент:
```json
{"jsonrpc":"2.0","id":1,"result":{
  "protocolVersion":"2024-11-05",
  "capabilities":{"tools":{}},
  "serverInfo":{"name":"demo-server","version":"1.0.0"}
}}
```

### 3. Notification initialized
Клиент -> Сервер (без ответа):
```json
{"jsonrpc":"2.0","method":"notifications/initialized","params":{}}
```

### 4. Получение списка инструментов
Клиент -> Сервер:
```json
{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}
```

Сервер возвращает список: hello, add, get_time

### 5. Вызов инструмента (опционально)
Клиент -> Сервер:
```json
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{
  "name":"add",
  "arguments":{"a":5,"b":3}
}}
```

Сервер -> Клиент:
```json
{"jsonrpc":"2.0","id":3,"result":{
  "content":[{"type":"text","text":"5 + 3 = 8"}]
}}
```

## Инструменты сервера

| Инструмент | Параметры | Что делает |
|-----------|-----------|-----------|
| `hello(name)` | name (string, required) | Приветствие |
| `add(a, b)` | a,b (number, required) | Сложение чисел |
| `get_time()` | — | Текущее время сервера |

## Архитектура

```
[mcp_client.py]  ──stdio pipe──►  [mcp_server.py]
      │                                  │
      │  initialize (JSON-RPC)            │
      │◄───── server_info ───────────────│
      │                                  │
      │  initialized (notification)       │
      │                                  │
      │  tools/list (JSON-RPC)            │
      │◄───── tools_list ───────────────│
```

## Безопасность
🔒 Всё локально — pipe между процессами на одном ПК. Никаких портов, никакого доступа извне.

## Что дальше (после успеха)
- Перенести клиент в Android (Kotlin)
- Перевести сервер на SSE (HTTP) для удалённого доступа с телефона
