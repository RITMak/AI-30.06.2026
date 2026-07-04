# 🧩 MCP в AiChat

**Model Context Protocol (MCP)** — протокол для интеграции внешних инструментов в AI-приложения.

В проекте реализовано **3 компонента**:
- `mcp_server.py` — сервер через stdin/stdout (для тестов на ПК)
- `mcp_server_sse.py` — сервер через HTTP + SSE (для подключения с телефона)
- `core:mcp` — Android-клиент (Kotlin, Ktor)

---

## 📁 Структура MCP-файлов

```
├── mcp_server.py           ← MCP-сервер (stdin/stdout)
├── mcp_server_sse.py       ← MCP-сервер (SSE/HTTP)
├── mcp_client.py           ← MCP-клиент (Python, для тестов)
├── MCP_README.md           ← этот файл
│
└── core/mcp/src/main/java/com/aichat/core/mcp/
    ├── McpClient.kt         ← Kotlin-клиент (Ktor HTTP)
    ├── McpManager.kt        ← управление подключением
    ├── McpConnectionState.kt ← состояния
    ├── McpModels.kt         ← JSON-RPC модели
    ├── McpQualifier.kt      ← Hilt-аннотация @McpServerUrl
    ├── McpModule.kt         ← Hilt DI модуль
    └── McpSettings.kt       ← DataStore (вкл/выкл MCP)
```

---

## 🚀 Вариант A — всё на одном ПК (stdin/stdout)

Быстрый тест без сети. Клиент запускает сервер как дочерний процесс, общение через pipe.

```bash
py mcp_client.py
```

**Что произойдёт:**
1. Клиент запускает `mcp_server.py`
2. Отправляет `initialize` — рукопожатие
3. Получает ответ с возможностями сервера
4. Запрашивает `tools/list`
5. Выводит список инструментов:

```
  >> hello     — Say hello to someone
  >> add       — Add two numbers
  >> get_time  — Get current server time
```

✅ Подходит для быстрой проверки, что MCP работает.

---

## 🌐 Вариант B — сервер на ПК, клиент на телефоне (SSE/HTTP)

### Шаг 1. Узнать IP ПК

```powershell
ipconfig
# → IPv4-адрес: 192.168.X.X  (ваш локальный IP)
```

Убедитесь, что телефон и ПК **в одной Wi-Fi сети**.

### Шаг 2. Запустить сервер

```bash
py mcp_server_sse.py
```

Вывод:
```
======================================================
   MCP Server (SSE) started!
   Address: http://<IP-ПК>:8080
   Health:  http://<IP-ПК>:8080/health
======================================================
Waiting for connection... (Ctrl+C to stop)
```

Сервер слушает порт **8080** на всех сетевых интерфейсах.

### Шаг 3. Проверить сервер (из браузера или curl)

```bash
# В браузере: http://localhost:8080/health
# Или через curl:
curl http://localhost:8080/health
# → {"status":"ok"}
```

### Шаг 4. Настроить Android-приложение

IP-адрес сервера хранится в `secrets.properties` (рядом с `build.gradle.kts`):

```properties
# ... другие ключи ...
LOCAL_SERVER_URL=http://<IP-ПК>:8080
```

### Шаг 5. Собрать и запустить

```bash
./gradlew assembleDebug
```

Установить APK на телефон.

### Шаг 6. Подключиться

1. Открыть `Settings` в приложении
2. Включить тумблер **MCP Server**
3. Статус сменится:
   - 🔄 `Connecting...` — идёт подключение
   - ✅ `Connected` — успех, список инструментов загружен
   - ❌ `Error` — ошибка (проверьте IP и что сервер запущен)

---

## 🛠 Инструменты сервера

| Инструмент    | Параметры                             | Описание                |
|---------------|---------------------------------------|-------------------------|
| `hello`       | `name` (string, **required**)         | Поприветствовать        |
| `add`         | `a` (number), `b` (number, **оба required**) | Сложить два числа |
| `get_time`    | _(нет параметров)_                    | Текущее время сервера   |

---

## 🔧 Диагностика

### Проблема: не запускается `py` команда
```bash
# Установите Python с https://python.org
# После установки перезапустите терминал
py --version
```

### Проблема: `curl` не установлен
```bash
# Используйте браузер: откройте http://localhost:8080/health
# Или установите curl:
winget install curl
```

### Проблема: телефон не видит сервер
- ✅ ПК и телефон в одной Wi-Fi сети?
- ✅ Брандмауэр Windows не блокирует порт 8080?
- ✅ IP-адрес в `secrets.properties` правильный?
  - На ПК: `ipconfig` → IPv4-адрес
  - На телефоне не должно быть активного VPN

### Проблема: порт 8080 занят
```bash
netstat -ano | findstr :8080
taskkill /PID <номер_процесса> /F
# Или изменить порт в mcp_server_sse.py (строка port = 8080)
```

---

## 🧪 Проверка MCP через Android Studio (без телефона)

Можно протестировать Kotlin-клиент прямо из кода:

```kotlin
mcpClient.connect()                // рукопожатие
val tools = mcpClient.listTools()  // список инструментов
mcpClient.close()                  // закрыть соединение
```

---

## 📌 Примечания

- 🔒 **Безопасность:** сервер открыт на всех интерфейсах (`0.0.0.0`). Любое устройство в Wi-Fi может подключиться. Не использовать в продакшене без HTTPS + аутентификации.
- 🔄 **Перезапуск:** при перезапуске приложения MCP подключается автоматически, если тумблер был включён.
- 📡 **Транспорт:** SSE (Server-Sent Events) — сервер шлёт события, клиент шлёт POST-запросы.
