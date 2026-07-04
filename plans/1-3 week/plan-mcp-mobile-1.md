# 🧩 MCP Mobile Integration — План

> Интеграция MCP-сервера таск-менеджера в AI-чат мобильного приложения

## 1. Цель

Mobile-приложение (Android/Kotlin) уже имеет:
- Чат с AI (DeepSeek / OpenRouter)
- MCP-клиент (core:mcp) который подключается к серверу mcp_server_sse.py

Сейчас AI-чат **не использует** MCP-инструменты.
Надо: когда AI решает что нужен таск-менеджер → вызывает MCP-инструменты
(create, list, get, update, delete) и продолжает диалог.

---

## 2. Архитектура вызова

`
┌──────────┐    POST /chat      ┌─────────────────┐
│ Пользователь │ ─────────────→ │  SendMessageUseCase │
│  (Compose)  │ ←────────────── │  (core:domain)    │
└──────────┘                   └────────┬────────┘
                                       │
                          ┌────────────┴────────────┐
                          │                         │
                          ▼                         ▼
                  ┌─────────────────┐     ┌────────────────┐
                  │ DeepSeekProvider │     │ McpClient      │
                  │ / OpenRouter    │     │ (core:mcp)     │
                  │ + tools         │     │ callTool()     │
                  └─────────────────┘     └───────┬────────┘
                                                   │
                                                   ▼
                                          ┌────────────────┐
                                          │ MCP-сервер     │
                                          │ POST /mcp      │
                                          │ task_store.py  │
                                          └────────────────┘
`

---

## 3. Модель данных — ToolModels.kt

**Новый файл:** eatures/models/src/main/java/com/aichat/features/models/provider/ToolModels.kt

`kotlin
@Serializable
data class Tool(
    val type: String = "function",
    val function: FunctionDef
)

@Serializable
data class FunctionDef(
    val name: String,
    val description: String = "",
    val parameters: JsonObject = JsonObject(emptyMap())
)

@Serializable
data class ToolCall(
    val id: String,
    val type: String = "function",
    val function: FunctionCall
)

@Serializable
data class FunctionCall(
    val name: String,
    val arguments: String  // JSON string
)
`

Конвертер ToolInfo → Tool:
`kotlin
fun ToolInfo.toOpenAiTool(): Tool = Tool(
    function = FunctionDef(
        name = name,
        description = description,
        parameters = inputSchema
    )
)
`

---

## 4. DeepSeekProvider — добавить tools

**Файл:** eatures/models/.../provider/DeepSeekProvider.kt

### 4.1. Добавить поле в request
`kotlin
@Serializable
data class DeepSeekChatRequest(
    val model: String,
    val messages: List<DeepSeekMessage>,
    val tools: List<Tool>? = null,       // ← новое
    @SerialName("tool_choice") val toolChoice: String? = null,  // ← новое
    val stream: Boolean = false
)
`

### 4.2. Добавить ToolCall в choice.message
`kotlin
@Serializable
data class DeepSeekMessage(
    val role: String? = null,
    val content: String? = null,
    @SerialName("tool_calls") val toolCalls: List<ToolCall>? = null  // ← новое
)
`

### 4.3. Обновить chat()
Сигнатура:
`kotlin
suspend fun chat(
    apiKey: String,
    modelId: String,
    messages: List<MessageDomain>,
    tools: List<Tool>? = null  // ← новое
): ChatResult
`

При 	ools != null:
- Добавить 	ools и 	ool_choice = "auto" в тело запроса
- После парсинга ответа вернуть 	oolCalls в ChatResult

---

## 5. OpenRouterProvider — добавить tools

**Файл:** eatures/models/.../provider/OpenRouterProvider.kt

Аналогично DeepSeekProvider.
OpenRouter уже OpenAI-совместим, те же поля.

---

## 6. ChatResult — расширить

**Файл:** eatures/models/.../provider/AiProvider.kt (или core/domain/...)

`kotlin
data class ChatResult(
    val fullText: String,
    val promptTokens: Int = 0,
    val completionTokens: Int = 0,
    val costUsd: Double = 0.0,
    val toolCalls: List<ToolCall>? = null,  // ← новое
    val toolResults: List<ToolResult>? = null  // ← новое (для цикла)
)

data class ToolResult(
    val toolCallId: String,
    val name: String,
    val content: String
)
`

---

## 7. McpManager — добавить getTools()

**Файл:** core/mcp/.../McpManager.kt

Добавить метод получения инструментов в OpenAI-формате:
`kotlin
fun getOpenAiTools(): List<Tool>? {
    val state = _state.value
    if (state is McpConnectionState.Connected) {
        return state.tools.map { it.toOpenAiTool() }
    }
    return null
}

// Отдельный метод для вызова
suspend fun callTool(name: String, args: Map<String, JsonElement>): String {
    return mcpClient.callTool(name, args)
}
`

---

## 8. SendMessageUseCase — MCP-цикл

**Файл:** core/domain/.../usecase/SendMessageUseCase.kt

### 8.1. Внедрить McpManager
`kotlin
class SendMessageUseCase @Inject constructor(
    ...
    private val mcpManager: McpManager  // ← новое
)
`

### 8.2. Добавить tools в метод invoke()
Сигнатура:
`kotlin
suspend operator fun invoke(
    chatId: String,
    text: String,
    provider: AiProvider,
    modelId: String,
    messagesHistory: List<MessageDomain>,
    customApiKey: String,
    memoryContext: MemoryContext? = null,
    chatState: ChatStateDomain? = null,
    stageSummaries: List<StageSummary> = emptyList(),
    tools: List<Tool>? = null  // ← новое
): SendMessageResult
`

### 8.3. Цикл tool_calls
После вызова провайдера и получения ChatResult:

`
if (result.toolCalls != null) {
    for (toolCall in result.toolCalls) {
        // парсим arguments из JSON-строки
        val args = Json.parseToJsonElement(toolCall.function.arguments).jsonObject
        // вызываем MCP
        val result = mcpManager.callTool(toolCall.function.name, args)
        // сохраняем результат
        toolResults.add(ToolResult(toolCall.id, toolCall.function.name, result))
    }
    // Отправляем toolResults обратно в LLM
    // LLM даёт финальный ответ
}
`

---

## 9. ChatViewModel — передавать tools

**Файл:** eatures/chat/.../ChatViewModel.kt

При отправке сообщения:
`kotlin
// Получить инструменты из MCP если подключен
val mcpTools = if (mcpManager.state.value is McpConnectionState.Connected) {
    mcpManager.getOpenAiTools()
} else null

// Передать в useCase
val result = sendMessageUseCase(
    ...,
    tools = mcpTools
)
`

Внедрить McpManager в ChatViewModel.

---

## 10. Файлы — итоговый список

| Действие | Файл |
|----------|------|
| **СОЗДАТЬ** | eatures/models/.../provider/ToolModels.kt |
| **ИЗМЕНИТЬ** | eatures/models/.../provider/DeepSeekProvider.kt |
| **ИЗМЕНИТЬ** | eatures/models/.../provider/OpenRouterProvider.kt |
| **ИЗМЕНИТЬ** | eatures/models/.../provider/AiProvider.kt (ChatResult) |
| **ИЗМЕНИТЬ** | core/mcp/.../McpManager.kt (+ getOpenAiTools, callTool) |
| **ИЗМЕНИТЬ** | core/domain/.../SendMessageUseCase.kt (+ MCP-цикл) |
| **ИЗМЕНИТЬ** | eatures/chat/.../ChatViewModel.kt (+ внедрить McpManager, передавать tools) |
| **ИЗМЕНИТЬ** | core/network/.../AiApiClient.kt (если нужно передавать tools в теле) |

---

## 11. Что НЕ делаем

- ❌ Не делаем экран задач в мобилке
- ❌ Не трогаем браузерную демку (server/)
- ❌ Не добавляем SSE-подписку (не нужна)
- ❌ Не меняем McpClient.kt — работает как есть
- ❌ Не трогаем Settings экран (только если тест-кнопка)

---

## 12. Порядок реализации

1. ToolModels.kt — data-классы
2. DeepSeekProvider.kt — tools + tool_calls
3. OpenRouterProvider.kt — tools + tool_calls
4. AiProvider.kt — ChatResult расширить
5. McpManager.kt — getOpenAiTools() + callTool()
6. SendMessageUseCase.kt — MCP-цикл
7. ChatViewModel.kt — внедрить McpManager, передавать tools

---

*План составлен: 28.06.2026*
