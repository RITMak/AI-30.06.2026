# План: Multi-MCP-Agent (3 сервера + Android)

## 1. Цель

Разбить текущий монолитный MCP-сервер на 3 независимых сервера:

1. **Task Server** (:8081) — задачи + скачивание файлов
2. **Reminder Server** (:8082) — напоминания + сводки
3. **Chat Server** (:8080) — LLM-чат + настройки + MCP-прокси

**Для веб-демо:** 3 сервера, каждый со своим веб-интерфейсом.
**Для Android:** 2 сервера (Task + Reminder), Android-чат использует их напрямую.

---
> **Обратная совместимость:** НЕ требуется.
> - Старые файлы данных (`server/data/tasks.json`, `server/data/reminders.json`, `server/data/settings.json`) — удаляются.
> - Android-приложение ставится с 0 (БД сбрасывается, настройки не сохраняются).
> - Никаких миграций, никакого сохранения старых данных.

---

## 2. Архитектура

### Веб-демо (браузер)

```
┌── Пользователь (браузер) ──────────────────────────┐
│  http://localhost:8081  →  Task Server (таблица)    │
│  http://localhost:8082  →  Reminder Server (список) │
│  http://localhost:8080  →  Chat Server (чат+настр)  │
└────────────────────────────────────────────────────┘
```

### Android

```
Android (встроенный чат)
  │
  ├── McpManager
  │     ├── taskClient ──────► Task Server (:8081)
  │     └── reminderClient ──► Reminder Server (:8082)
  │
  ├── getOpenAiTools() → merge инструментов с обоих серверов
  └── callTool(name, args) → роутинг по имени инструмента
```

### Chat Server (только для веб-демо)

```
Web Browser ──► Chat Server (:8080)
                    │
                    ├── LLM чат (DeepSeek/OpenRouter)
                    ├── MCP-прокси → Task Server (:8081)
                    └── MCP-прокси → Reminder Server (:8082)
```

Chat Server принимает `tools/list` → консолидирует инструменты с Task + Reminder.
Chat Server принимает `tools/call` → проксирует на нужный сервер по имени инструмента.

---

## 3. Инструменты каждого сервера

### Task Server (:8081)

| Инструмент | Параметры | Описание |
|-----------|-----------|----------|
| `create` | title, description, priority, scheduled_date, scheduled_time | Создать задачу |
| `list` | status_filter, include_deleted | Список задач |
| `get` | task_id | Получить задачу по ID |
| `update` | task_id, title, description, status, priority, scheduled_date, scheduled_time | Обновить задачу |
| `delete` | task_id | Мягкое удаление |
| `hard_delete` | task_id | Полное удаление |
| `search_tasks` | query, status_filter, date_from, date_to | Поиск задач |
| `save_to_file` | filename, content, format | Сохранить данные в файл |
| `run_search_pipeline` | query, status_filter, date_from, date_to, format, filename | Цепочка: поиск → суммаризация → сохранение |

**Веб-интерфейс:** страница задач (таблица с группировкой по датам)
**Endpoint:** `/download` — скачивание файлов

### Reminder Server (:8082)

| Инструмент | Параметры | Описание |
|-----------|-----------|----------|
| `schedule_reminder` | title, description, scheduled_at, interval_seconds | Создать напоминание |
| `cancel_reminder` | reminder_id | Отменить напоминание |
| `list_reminders` | include_fired | Список напоминаний |
| `summarize_tasks` | period | Сводка задач по периоду |
| `get_daily_report` | date | Ежедневный отчёт |

**Веб-интерфейс:** страница напоминаний + сводка
**ScheduleManager:** периодическая проверка срабатываний

### Chat Server (:8080)

- LLM-клиент (DeepSeek / OpenRouter)
- MCP-клиенты к Task Server (:8081) и Reminder Server (:8082)
- `tools/list` → консолидированный список
- `tools/call` → прокси на нужный сервер
- **Веб-интерфейс:** чат + настройки (API-ключи, модель)
- **Settings:** только на Chat Server (API-ключи не нужны Task/Reminder)

---

## 4. Long Flow (межсерверный)

Сценарий через Chat Server (веб-демо) или Android:

```
User: "Создай задачу купить молоко на завтра и напомни утром"

1-й вызов LLM:
  → LLM решает: нужны 2 инструмента
  → tool_calls:
     1. Task Server : create(title="Купить молоко", scheduled_date="2026-06-30")
     2. Reminder Server : schedule_reminder(title="Купить молоко", scheduled_at="2026-06-30T09:00")

2-й вызов LLM (с результатами):
  → "✅ Задача #42 создана на 30 июня. Напоминание установлено на 9:00."
```

---

## 5. Изменения в Android

### 5.1 McpManager — 2 подключения + роутинг

```kotlin
class McpManager @Inject constructor(
    private val taskClient: McpClient,        // → :8081
    private val reminderClient: McpClient     // → :8082
) {
    private val _taskState = MutableStateFlow<McpConnectionState>(Disconnected)
    private val _reminderState = MutableStateFlow<McpConnectionState>(Disconnected)

    fun connectTask(scope)       // подключиться к Task Server
    fun connectReminder(scope)   // подключиться к Reminder Server
    fun disconnectTask()
    fun disconnectReminder()

    fun getOpenAiTools(): List<Tool>?
    // merge: taskState.tools + reminderState.tools

    suspend fun callTool(name: String, args: Map<String, JsonElement>): String
    // роутинг по имени:
    //   Task: create/list/get/update/delete/hard_delete/search_tasks/save_to_file/run_search_pipeline
    //   Reminder: schedule_reminder/cancel_reminder/list_reminders/summarize_tasks/get_daily_report
}
```

### 5.2 AppModule — 2 URL

```kotlin
@Provides @Singleton @TaskServerUrl
fun provideTaskServerUrl(): String = BuildConfig.TASK_SERVER_URL

@Provides @Singleton @ReminderServerUrl
fun provideReminderServerUrl(): String = BuildConfig.REMINDER_SERVER_URL
```

### 5.3 secrets.properties

```properties
TASK_SERVER_URL=http://192.168.1.100:8081
REMINDER_SERVER_URL=http://192.168.1.100:8082
```

### 5.4 UI — 2 переключателя

На экране настроек (Settings):
- **Task Server** 🔘 вкл/выкл
- **Reminder Server** 🔘 вкл/выкл

---

## 6. Файлы

### Создать

| Файл | Описание |
|------|----------|
| `server/task_server.py` | Task Server (:8081) |
| `server/reminder_server.py` | Reminder Server (:8082) |
| `server/chat_server.py` | Chat Server (:8080) + MCP-прокси |
| `server/start_task.bat` | Запуск Task Server |
| `server/start_reminder.bat` | Запуск Reminder Server |
| `server/start_chat.bat` | Запуск Chat Server |
| `server/start_all.bat` | Запуск всех трёх |
| `server/web/task_templates.py` | HTML-шаблоны для задач |
| `server/web/reminder_templates.py` | HTML-шаблоны для напоминаний |
| `server/web/chat_templates.py` | HTML-шаблоны для чата + настроек |

### Изменить

| Файл | Изменение |
|------|-----------|
| `core/mcp/.../McpManager.kt` | 2 подключения + роутинг |
| `core/mcp/.../McpModule.kt` | 2 квалификатора + 2 клиента |
| `core/mcp/.../McpQualifier.kt` | @TaskServerUrl, @ReminderServerUrl |
| `app/.../di/AppModule.kt` | 2 URL |
| `secrets.properties` | TASK_SERVER_URL, REMINDER_SERVER_URL |
| `core/domain/.../SendMessageUseCase.kt` | Без изменений (уже работает) |
| `features/chat/.../ChatViewModel.kt` | Без изменений (уже работает) |

### Удалить

| Файл | Причина |
|------|---------|
| `server/main.py` | Заменён на 3 сервера |
| `server/mcp_server.py` | Дубль |

### Остаются без изменений

- `server/storage/task_store.py`
- `server/storage/reminder_store.py`
- `server/core/summary_engine.py`
- `server/scheduler/schedule_manager.py`
- `server/core/mcp_handler.py` (переделать — параметризовать какие инструменты регистрировать)
- `server/core/llm_client.py`

---

## 7. Порядок реализации

1. Рефакторинг `server/core/config.py` — 3 секции конфига
2. `server/task_server.py` — выделить только TaskStore + MCP-инструменты задач + веб
3. `server/reminder_server.py` — выделить только ReminderStore + MCP-инструменты напоминаний + веб
4. `server/chat_server.py` — LLM + MCP-клиенты к двум серверам + веб
5. Удалить `server/main.py`, `server/mcp_server.py`
6. `server/web/` — разделить HTML-шаблоны
7. `.bat` файлы запуска
8. Android: McpQualifier (2 аннотации)
9. Android: McpModule (2 клиента)
10. Android: AppModule (2 URL)
11. Android: McpManager (2 стейта + роутинг)
12. Android: secrets.properties

---

## 8. Проверка

- [ ] Task Server запускается на :8081, показывает задачи в браузере
- [ ] Reminder Server запускается на :8082, показывает напоминания
- [ ] Chat Server запускается на :8080, показывает чат + настройки
- [ ] Chat Server проксирует tools/list + tools/call на Task/Reminder
- [ ] Android подключается к Task и Reminder независимо
- [ ] LLM-цикл работает через 2 сервера (создать задачу + напомнить)
- [ ] Long Flow работает (create → schedule → update)