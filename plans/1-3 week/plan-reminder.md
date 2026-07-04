# Plan: MCP Reminder + Scheduler (24/7 Agent)

## 1. Цель
Добавить в MCP-сервер отложенное/периодическое выполнение: напоминания, ежедневные сводки.
Сервер управляет расписанием, Android (AiChat) показывает уведомления + UI.
Браузер = демо-стенд для ручной проверки.

---

## 2. Архитектура

```
┌─────────────────────────────────┐
│  MCP Server (mcp_server_sse)    │  24/7 asyncio
│  ┌───────────────────────────┐  │
│  │  ScheduleManager         │  │  background loop (10с)
│  │  ├─ get_due_reminders()  │  │
│  │  └─ fire_reminder()      │  │
│  ├───────────────────────────┤  │
│  │  ReminderStore            │  │  reminders.json
│  ├───────────────────────────┤  │
│  │  SummaryEngine            │  │  агрегация задач
│  └───────────────────────────┘  │
│                                 │
│  MCP tools:                     │
│  schedule_reminder              │
│  cancel_reminder                │
│  list_reminders                 │
│  summarize_tasks                │
│  get_daily_report               │
│                                 │
│  REST (для Android):            │
│  GET /api/reminders/pending     │
│  POST /api/reminders/ack        │
│  GET /api/summary               │
│                                 │
│  SSE (для браузера):            │
│  init | reminder_fired          │
└──────────┬──────────────────────┘
           │ HTTP
           ▼
┌──────────────────────────────┐
│ Android (AiChat)             │
│                              │
│ WorkManager:                 │
│  McpWorker (15 мин)          │  → GET /api/reminders/pending
│                              │  → NotificationManager.show()
│                              │
│ UI (BottomBar 2 вкладки):    │
│  💬 Чат                      │
│  🔔 Напоминания              │  → RemindersScreen
│                              │
│ Системные сообщения в чате:  │  → reminders как role:system
│                              │
│ NotificationChannel:         │
│  mcp_reminders               │
│  mcp_summary                 │
└──────────────────────────────┘
           │
           ▼
┌──────────────────────┐
│ Браузер (демо)       │
│ Web UI + SSE         │
│ всплывашка при       │
│ reminder_fired       │
└──────────────────────┘
```

---

## 3. Новые MCP-инструменты (на сервере)

| Инструмент | Параметры | Описание |
|-----------|----------|----------|
| `schedule_reminder` | title (req), description (opt), scheduled_at (req, ISO), interval_seconds (opt, null=однократно) | Создать напоминание |
| `cancel_reminder` | reminder_id (int, req) | Отменить |
| `list_reminders` | include_fired (bool, opt) | Список |
| `summarize_tasks` | period (opt: "today"/"week"/"all") | Агрегированная сводка |
| `get_daily_report` | date (opt, default=today) | Дневной отчёт |

---

## 4. ReminderStore (reminders.json)

```json
{
  "reminders": [
    {
      "id": 1,
      "title": "Проверить почту",
      "description": "",
      "scheduled_at": "2026-06-29T15:00:00",
      "interval_seconds": null,
      "last_fired_at": null,
      "fired_count": 0,
      "ack_by_client": false,
      "created_at": "2026-06-29T10:00:00"
    }
  ],
  "next_id": 2
}
```

**Поле ack_by_client:** false = Android ещё не показал уведомление. После показа = true.

---

## 5. ScheduleManager (background loop)

- asyncio-задача в `main()` сервера
- проверка каждые 10 секунд
- `get_due(now)` — reminders где `scheduled_at <= now` и `last_fired_at != scheduled_at`
- для каждого:
  - помечает `last_fired_at = now`, `fired_count++`
  - SSE-событие `reminder_fired` (для браузера)
  - если `interval_seconds` — перепланирует
  - однократные — оставляет `ack_by_client: false`
- `ack_by_client: true` — только после подтверждения от Android

---

## 6. SummaryEngine

```python
def summarize(period="today"):
    return {
        "total": 15,
        "by_status": {"todo": 5, "in_progress": 3, "done": 7},
        "overdue": 2,
        "by_priority": {"high": 4, "medium": 8, "low": 3},
        "today_tasks": 3,
        "next_due": "2026-06-29T15:00:00"
    }
```

---

## 7. REST-ручки (для Android)

| Путь | Метод | Ответ | Описание |
|------|-------|-------|----------|
| `/api/reminders/pending` | GET | `[reminder...]` | Неподтверждённые reminders с `ack_by_client = false` |
| `/api/reminders/ack` | POST | `{"status": "ok"}` | Подтвердить: `{reminder_id: int}` |
| `/api/summary` | GET | `{...сводка...}` | Последняя сводка |

---

## 8. Android-часть (AiChat, одно приложение)

### 8.1. Зависимости (build.gradle.kts)

```kotlin
// В libs.versions.toml
work-runtime-ktx = { group = "androidx.work", name = "work-runtime-ktx", version = "2.10.0" }
hilt-work = { group = "androidx.hilt", name = "hilt-work", version = "1.2.0" }
```

### 8.2. McpNotificationWorker (фоновый)

```kotlin
@HiltWorker
class McpNotificationWorker @AssistedInject constructor(
    @Assisted appContext: Context,
    @Assisted params: WorkerParameters,
    private val mcpClient: McpClient,
    private val notificationHelper: McpNotificationHelper
) : CoroutineWorker(appContext, params) {

    override suspend fun doWork(): Result {
        // 1. GET /api/reminders/pending
        val pending = fetchPendingReminders()
        // 2. Для каждого — показать Notification
        pending.forEach { notificationHelper.showReminder(it) }
        // 3. Подтвердить
        pending.forEach { ackReminder(it.id) }
        // 4. GET /api/summary — раз в 24ч
        val lastSummary = fetchLastSummary()
        if (shouldShowSummary()) notificationHelper.showSummary(lastSummary)
        return Result.success()
    }
}
```

### 8.3. McpNotificationHelper

```kotlin
class McpNotificationHelper(private val context: Context) {
    fun createChannels() { ... }
    fun showReminder(reminder: Reminder) { ... }
    fun showSummary(summary: Summary) { ... }
}
```

### 8.4. Настройка WorkManager

```kotlin
// В McpModule или Application
val workRequest = PeriodicWorkRequestBuilder<McpNotificationWorker>(
    15, TimeUnit.MINUTES
).build()
WorkManager.getInstance(context).enqueueUniquePeriodicWork(
    "mcp_reminders",
    ExistingPeriodicWorkPolicy.KEEP,
    workRequest
)
```

### 8.5. UI — два варианта показа (оба включены)

#### Вариант А: BottomBar вкладка "🔔 Напоминания"

- Добавить `BottomNavBar` в `MainActivity` с 2 вкладками:
  - 💬 Чат → `CreateChatScreen` / `ChatScreen`
  - 🔔 Напоминания → новая `RemindersScreen`
- `RemindersScreen`:
  - список активных напоминаний (title, time, periodic)
  - история сработавших (gray, отметка времени)
  - кнопка "Создать напоминание" → открывает чат с промптом
  - кнопка "Сводка" → показывает popup/snackbar с `summarize_tasks`
- Навигация: `NavHost` с `chat` / `reminders` composable

#### Вариант B: Системные сообщения в чате

- Когда `McpNotificationWorker` получает pending reminder:
  - добавляет сообщение в `chat_history` Android (локально):
    `{role: "system", text: "🔔 Сработало напоминание: Проверить почту"}`
  - при следующем открытии чата пользователь видит это сообщение
- SSE-событие `reminder_fired` на сервере тоже пишет в `chat_history` сервера
- Чат отображает системные сообщения как `msg-bot`

### 8.6. NotificationChannel

- `mcp_reminders` — для напоминаний
- `mcp_summary` — для сводок
- Создаются в `MainActivity.onCreate()`

---

## 9. Изменения в файлах

### Сервер (Python):
- `server/reminder_store.py` (НОВЫЙ) — ReminderStore + reminders.json
- `server/schedule_manager.py` (НОВЫЙ) — ScheduleManager + background loop
- `server/summary_engine.py` (НОВЫЙ) — SummaryEngine
- `server/mcp_server_sse.py` — MCP инструменты + REST /api/reminders/* + /api/summary

### Android (Kotlin):
- `core/mcp/src/.../McpNotificationWorker.kt` (НОВЫЙ)
- `core/mcp/src/.../McpNotificationHelper.kt` (НОВЫЙ)
- `core/mcp/src/.../di/McpModule.kt` — Worker + HiltWorker
- `app/src/.../MainActivity.kt` — BottomBar + NavHost + NotificationChannels
- `app/src/.../ui/reminders/RemindersScreen.kt` (НОВЫЙ) — вкладка 🔔
- `app/src/.../ui/reminders/RemindersViewModel.kt` (НОВЫЙ) — список напоминаний
- `gradle/libs.versions.toml` — work-runtime-ktx, hilt-work
- `app/build.gradle.kts` — зависимости

---

## 10. Сценарий проверки

```
1. Запустить сервер: python mcp_server_sse.py
2. Открыть http://localhost:8080/chat
3. Написать: "напомни через 10 секунд проверить почту"
4. LLM → schedule_reminder → ReminderStore сохранён
5. Через 10 сек ScheduleManager срабатывает:
   - SSE → браузер (всплывашка)
   - reminders.json: last_fired_at=now, ack_by_client=false
6. Android (ручное дёргание или WorkManager):
   - вкладка 🔔 показывает активное напоминание
   - GET /api/reminders/pending → получил
   - Native Notification "🔔 Проверить почту"
   - POST /api/reminders/ack → ack_by_client=true
   - в чате появилось system-сообщение
```

---

## 11. Порядок реализации

1. `reminder_store.py` — CRUD + persist
2. `summary_engine.py` — агрегация
3. `schedule_manager.py` — background loop + SSE
4. `mcp_server_sse.py` — новые MCP-инструменты + REST
5. Web UI — вкладка "🔔 Напоминания" (демо, браузер)
6. Android — `McpNotificationHelper` + NotificationChannel
7. Android — `McpNotificationWorker` + WorkManager
8. Android — `RemindersScreen` + `RemindersViewModel` (BottomBar)
9. Android — системные сообщения reminders в чате

---

*План обновлён: 29.06.2026*