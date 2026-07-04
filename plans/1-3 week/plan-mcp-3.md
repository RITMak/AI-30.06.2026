# План MCP — Шаг 3: Состояние подключения в Android-приложении

## Цель
- UI показывает, подключен ли MCP-сервер
- Кнопка "включить/выключить" MCP
- Автоматическое подключение при запуске (если было включено)
- Сохранение настройки между сессиями

---

## Архитектура

```
UI (Compose) ──наблюдает──► McpViewModel ──► McpManager ──► McpClient
                                │                  │
                                ▼                  ▼
                         DataStore            http://ПК:8080
                         (вкл/выкл)
```

---

## 1. McpConnectionState — состояние подключения

```kotlin
// core/mcp/.../McpConnectionState.kt

sealed interface McpConnectionState {
    data object Disconnected : McpConnectionState
    data object Connecting : McpConnectionState
    data class Connected(val tools: List<ToolInfo>) : McpConnectionState
    data class Error(val message: String) : McpConnectionState
}
```

---

## 2. McpManager — управление состоянием

Новый класс в `:core:mcp`, который:
- Содержит `StateFlow<McpConnectionState>`
- Метод `connect()` — запускает подключение в корутине
- Метод `disconnect()` — закрывает соединение
- При ошибке — переводит в состояние Error
- Singleton через Hilt

```kotlin
// core/mcp/.../McpManager.kt

@Singleton
class McpManager @Inject constructor(
    private val mcpClient: McpClient
) {
    private val _state = MutableStateFlow<McpConnectionState>(McpConnectionState.Disconnected)
    val state: StateFlow<McpConnectionState> = _state.asStateFlow()

    // Подключиться (в корутине)
    fun connect(scope: CoroutineScope)
    
    // Отключиться
    fun disconnect()
}
```

---

## 3. McpViewModel — ViewModel для UI

```kotlin
// app/.../mcp/McpViewModel.kt

@HiltViewModel
class McpViewModel @Inject constructor(
    private val mcpManager: McpManager,
    private val dataStore: DataStore<Preferences>  // для сохранения вкл/выкл
) : ViewModel() {
    
    val connectionState: StateFlow<McpConnectionState>
    val isEnabled: StateFlow<Boolean>  // сохранённая настройка

    fun toggle()      // включить/выключить MCP
    fun connect()     // подключиться сейчас
    fun disconnect()  // отключиться
}
```

---

## 4. DataStore — сохранение настройки

Используем существующий DataStore Preferences (уже в проекте).

```kotlin
// app/.../mcp/McpSettings.kt

class McpSettings @Inject constructor(
    private val dataStore: DataStore<Preferences>
) {
    val isEnabled: Flow<Boolean>
    suspend fun setEnabled(enabled: Boolean)
}
```

---

## 5. McpModule — обновить DI

Добавить в McpModule:
- `provideMcpManager()`

---

## 6. UI-компонент (Compose)

### Вариант A: Добавить в экран Settings

В модуле `:features:settings` уже есть экран настроек.
Добавить туда карточку "MCP Server":

```
┌──────────────────────────────────┐
│  MCP Server                  🔘  │  ← switch вкл/выкл
│  Status: ● Connected            │  ← зелёный/красный индикатор
│  Address: 100.75.226.125:8080   │
│  Tools: hello, add, get_time    │  ← список если подключено
│  [🔄 Reconnect]                 │  ← кнопка переподключения
└──────────────────────────────────┘
```

### Вариант B: Отдельный экран MCP Tools

Добавить новый пункт в навигацию (bottom bar или drawer).

### Вариант C: Статус-бар вверху (меньше)

Маленький индикатор в верхней части экрана чата:
```
┌──────────────────────────┐
│  💬 AiChat    ● MCP ○    │  ← зелёный/серый кружок
```
При нажатии — открывается диалог с деталями.

---

## 7. Поведение

### Сервер выключен (по умолчанию)
- Всё работает как сейчас, MCP не используется
- Индикатор серый/красный
- UI не затронут

### Пользователь включает MCP
- Переключатель в Settings → ON
- Появляется индикатор "Connecting..." (жёлтый)
- McpManager пытается подключиться к серверу

### Успешное подключение
- Индикатор становится зелёным
- Показывается список инструментов
- McpClient готов к вызовам

### Ошибка подключения
- Индикатор красный
- Показывается сообщение об ошибке
- Кнопка "Retry"

### Пользователь выключает MCP
- Соединение закрывается
- Индикатор серый
- Настройка сохраняется в DataStore

### При перезапуске приложения
- Читаем isEnabled из DataStore
- Если true → автоматически connect()

---

## 8. Файлы, которые нужно создать/изменить

### Новые файлы:
```
core/mcp/src/main/java/.../mcp/
  ├── McpConnectionState.kt   — состояния
  └── McpManager.kt          — управление подключением

app/src/main/java/.../mcp/
  ├── McpSettings.kt         — DataStore (вкл/выкл)
  └── McpViewModel.kt        — ViewModel

features/settings/.../settings/
  └── McpSettingsCard.kt     — UI-компонент (Compose)
```

### Изменяемые файлы:
```
core/mcp/.../McpModule.kt    — добавить provideMcpManager
features/settings/.../SettingsScreen.kt — добавить карточку MCP
app/.../di/AppModule.kt      — если нужно
```

---

## 9. Пошаговый план реализации

1. Создать `McpConnectionState.kt` в `:core:mcp`
2. Создать `McpManager.kt` в `:core:mcp`
3. Обновить `McpModule.kt` — добавить provideMcpManager
4. Создать `McpSettings.kt` в `:app` (DataStore для isEnabled)
5. Создать `McpViewModel.kt` в `:app`
6. Найти экран Settings в `:features:settings` и изучить его структуру
7. Создать `McpSettingsCard.kt` — UI-компонент
8. Добавить карточку в SettingsScreen
9. Проверить сборку и запуск
