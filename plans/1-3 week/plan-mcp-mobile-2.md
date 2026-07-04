# 🧩 MCP Mobile Integration — Итоговый план (v2)

> Интеграция MCP-сервера таск-менеджера в AI-чат мобильного приложения
> Принятые решения после обсуждения

---

## 1. Ключевые решения

| Вопрос | Решение | Почему |
|--------|---------|--------|
| AiProviderService интерфейс | **Расширить**: добавить `tools: List<Tool>? = null` | Просто, обратная совместимость не нужна |
| Tool-сообщения (role="tool") | **Добавить `Role.TOOL`** в Role.kt | Правильно с точки зрения OpenAI API |
| Когда передавать tools в LLM | **Всегда**, если MCP включён в настройках | LLM сама решает. Токены дешёвые (~$0.000042/запрос) |
| Множественные MCP серверы | **Пока один** (server/task_store.py) | McpManager готов к расширению |
| AiApiClient | **Не трогать** | Generic postChatRequest работает и с tools |

---

## 2. Архитектура вызова

```
┌──────────┐    POST /chat      ┌──────────────────┐
│ Пользователь │ ─────────────→ │  SendMessageUseCase │
│  (Compose)  │ ←────────────── │  (core:domain)     │
└──────────┘                   └────────┬─────────┘
                                        │
                           ┌────────────┴────────────┐
                           │                         │
                           ▼                         ▼
                   ┌─────────────────┐     ┌────────────────┐
                   │ DeepSeekProvider │     │ McpManager     │
                   │ / OpenRouter    │     │ getOpenAiTools │
                   │ + tools         │     │ callTool()     │
                   └─────────────────┘     └───────┬────────┘
                                                    │
                                                    ▼
                                           ┌────────────────┐
                                           │ MCP-сервер     │
                                           │ POST /mcp      │
                                           │ task_store.py  │
                                           └────────────────┘
```

### MCP-цикл (2 вызова к LLM):

```
1-й вызов: chat(tools + messages) → LLM → tool_calls + text
                     │
                     ▼
              Выполнить MCP: callTool(name, args) → результат
                     │
                     ▼
2-й вызов: chat(messages + tool_results) → LLM → финальный ответ
```

---

## 3. Модель данных — ToolModels.kt

**СОЗДАТЬ:** `features/models/src/main/java/com/aichat/features/models/provider/ToolModels.kt`

```kotlin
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

// Конвертер ToolInfo → Tool
fun ToolInfo.toOpenAiTool(): Tool = Tool(
    function = FunctionDef(
        name = name,
        description = description,
        parameters = inputSchema
    )
)
```

---

## 4. Role — расширить

**ИЗМЕНИТЬ:** `core/model/src/main/java/com/aichat/core/model/Role.kt`

```kotlin
enum class Role {
    USER,
    ASSISTANT,
    SYSTEM,
    TOOL        // ← новое
}
```

---

## 5. MessageDomain — добавить поля для tool-сообщений

**ИЗМЕНИТЬ:** `core/domain/src/main/java/com/aichat/core/domain/model/MessageDomain.kt`

Добавить:
- `val toolCallId: String? = null`
- `val toolName: String? = null`

---

## 6. ChatResult — расширить

**ИЗМЕНИТЬ:** `core/domain/src/main/java/com/aichat/core/domain/service/ChatResult.kt`

```kotlin
data class ChatResult(
    val fullText: String,
    val totalTokens: Int,
    val promptTokens: Int,
    val completionTokens: Int,
    val costUsd: Double,
    val promptCost: Double = 0.0,
    val completionCost: Double = 0.0,
    val toolCalls: List<ToolCall>? = null,              // ← новое
    val toolResultsMessages: List<MessageDomain>? = null // ← новое (готовые tool-сообщения для 2-го вызова)
)
```

---

## 7. AiProviderService — расширить интерфейс

**ИЗМЕНИТЬ:** `core/domain/src/main/java/com/aichat/core/domain/service/AiProviderService.kt`

```kotlin
interface AiProviderService {
    suspend fun chat(
        apiKey: String,
        modelId: String,
        messages: List<MessageDomain>,
        tools: List<Tool>? = null   // ← новое
    ): ChatResult
}
```

---

## 8. DeepSeekProvider — tools в запрос

**ИЗМЕНИТЬ:** `features/models/src/main/java/com/aichat/features/models/provider/DeepSeekProvider.kt`

### 8.1. DeepSeekChatRequest — добавить поля
```kotlin
data class DeepSeekChatRequest(
    val model: String,
    val messages: List<DeepSeekMessage>,
    val tools: List<Tool>? = null,
    @SerialName("tool_choice") val toolChoice: String? = null,
    val stream: Boolean = false
)
```

### 8.2. DeepSeekMessage — добавить tool_calls
```kotlin
data class DeepSeekMessage(
    val role: String? = null,
    val content: String? = null,
    @SerialName("tool_calls") val toolCalls: List<ToolCall>? = null  // ← новое
)
```

### 8.3. chat() — обновить
- Если `tools != null` → добавить в body + `tool_choice = "auto"`
- После парсинга: извлечь tool_calls из `parsed.choices[0].message`
- Вернуть toolCalls в ChatResult

---

## 9. OpenRouterProvider — tools в запрос

**ИЗМЕНИТЬ:** `features/models/src/main/java/com/aichat/features/models/provider/OpenRouterProvider.kt`

Аналогично DeepSeekProvider. OpenRouter OpenAI-совместим.

---

## 10. McpManager — добавить getOpenAiTools() + callTool()

**ИЗМЕНИТЬ:** `core/mcp/src/main/java/com/aichat/core/mcp/McpManager.kt`

```kotlin
fun isConnected(): Boolean = _state.value is McpConnectionState.Connected

fun getOpenAiTools(): List<Tool>? {
    val state = _state.value
    if (state is McpConnectionState.Connected) {
        return state.tools.map { it.toOpenAiTool() }
    }
    return null
}

suspend fun callTool(name: String, args: Map<String, JsonElement>): String {
    return mcpClient.callTool(name, args)
}
```

---

## 11. SendMessageUseCase — MCP-цикл

**ИЗМЕНИТЬ:** `core/domain/src/main/java/com/aichat/core/domain/usecase/SendMessageUseCase.kt`

### 11.1. Внедрить McpManager
```kotlin
class SendMessageUseCase @Inject constructor(
    ...
    private val mcpManager: McpManager   // ← новое
)
```

### 11.2. Параметр tools в invoke()
```kotlin
suspend operator fun invoke(
    ...,
    tools: List<Tool>? = null   // ← новое
): SendMessageResult
```

### 11.3. MCP-цикл (после 1-го вызова LLM)
```kotlin
val result = providerService.chat(apiKey, modelId, finalHistory, tools)

if (result.toolCalls != null) {
    val toolResults = mutableListOf<MessageDomain>()
    for (toolCall in result.toolCalls) {
        val args = Json.parseToJsonElement(toolCall.function.arguments).jsonObject
        val mcpResult = mcpManager.callTool(toolCall.function.name, args)
        toolResults.add(MessageDomain(
            role = Role.TOOL,
            toolCallId = toolCall.id,
            toolName = toolCall.function.name,
            text = mcpResult
        ))
    }
    // 2-й вызов LLM с результатами инструментов
    val finalResult = providerService.chat(
        apiKey, modelId,
        messages = finalHistory + toolResults,
        tools = null // tools уже не нужны на 2-м вызове
    )
    // Токены суммировать с первым вызовом
    // Вернуть finalResult.fullText
}
```

### 11.4. Что не сохраняется в историю чата
- Tool-сообщения (role=TOOL) **не сохраняются** в messageRepository
- Пользователь их не видит
- Токены tool-сообщений НЕ считаются в историю

---

## 12. ChatViewModel — внедрить McpManager + передавать tools

**ИЗМЕНИТЬ:** `features/chat/src/main/java/com/aichat/features/chat/ChatViewModel.kt`

```kotlin
// Внедрить McpManager
private val mcpManager: McpManager

// При отправке:
val mcpTools = if (mcpManager.isConnected()) {
    mcpManager.getOpenAiTools()
} else null

val result = sendMessageUseCase(
    ...,
    tools = mcpTools
)
```

---

## 13. Файлы — итоговый список

| Действие | Файл |
|----------|------|
| **ИЗМЕНИТЬ** | `core/model/.../Role.kt` (+ TOOL) |
| **ИЗМЕНИТЬ** | `core/domain/.../model/MessageDomain.kt` (+ toolCallId, toolName) |
| **СОЗДАТЬ** | `features/models/.../provider/ToolModels.kt` |
| **ИЗМЕНИТЬ** | `core/domain/.../service/ChatResult.kt` (+ toolCalls, toolResultsMessages) |
| **ИЗМЕНИТЬ** | `core/domain/.../service/AiProviderService.kt` (+ tools) |
| **ИЗМЕНИТЬ** | `features/models/.../provider/DeepSeekProvider.kt` |
| **ИЗМЕНИТЬ** | `features/models/.../provider/OpenRouterProvider.kt` |
| **ИЗМЕНИТЬ** | `core/mcp/.../McpManager.kt` (+ getOpenAiTools, callTool, isConnected) |
| **ИЗМЕНИТЬ** | `core/domain/.../SendMessageUseCase.kt` (+ MCP-цикл) |
| **ИЗМЕНИТЬ** | `features/chat/.../ChatViewModel.kt` (+ McpManager, tools) |

---

## 14. Порядок реализации

1. **Role.kt** — добавить TOOL
2. **MessageDomain.kt** — добавить toolCallId, toolName
3. **ToolModels.kt** — data-классы + конвертер
4. **ChatResult.kt** — расширить
5. **AiProviderService.kt** — расширить интерфейс
6. **DeepSeekProvider.kt** — tools + tool_calls
7. **OpenRouterProvider.kt** — tools + tool_calls
8. **McpManager.kt** — getOpenAiTools(), callTool(), isConnected()
9. **SendMessageUseCase.kt** — внедрить McpManager, MCP-цикл
10. **ChatViewModel.kt** — внедрить McpManager, передавать tools

---

## 15. Что НЕ делаем

- ❌ Экран задач в мобилке
- ❌ Множественные MCP серверы (пока)
- ❌ Семантический триггер для tools (always передаём)
- ❌ Меняем McpClient.kt
- ❌ Меняем AiApiClient.kt
- ❌ Settings экран (только если тест-кнопка)

---

*План составлен: 28.06.2026*
*Версия: 2 (с учётом обсуждения)*