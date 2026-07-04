package com.aichat.core.mcp

import com.aichat.core.model.FunctionDef
import com.aichat.core.model.Tool
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonElement
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Holds tools from one server with its client reference.
 */
data class ServerTools(
    val label: String,
    val tools: List<ToolInfo>,
    val client: McpClient
)

@Singleton
class McpManager @Inject constructor(
    @TaskServerUrl private val taskClient: McpClient,
    @ReminderServerUrl private val reminderClient: McpClient
) {
    private val _taskState = MutableStateFlow<McpConnectionState>(McpConnectionState.Disconnected)
    val taskState: StateFlow<McpConnectionState> = _taskState.asStateFlow()

    private val _reminderState = MutableStateFlow<McpConnectionState>(McpConnectionState.Disconnected)
    val reminderState: StateFlow<McpConnectionState> = _reminderState.asStateFlow()

    // Routing map: tool name -> McpClient, rebuilt on each getOpenAiTools()
    private val _toolToClient = mutableMapOf<String, McpClient>()

    /** Подключиться к Task Server */
    fun connectTask(scope: CoroutineScope) {
        if (_taskState.value is McpConnectionState.Connecting) return
        _taskState.value = McpConnectionState.Connecting
        scope.launch {
            try {
                taskClient.connect()
                val tools = taskClient.listTools()
                _taskState.value = McpConnectionState.Connected(tools = tools)
            } catch (e: Exception) {
                _taskState.value = McpConnectionState.Error(message = e.message ?: "Unknown error")
            }
        }
    }

    /** Подключиться к Reminder Server */
    fun connectReminder(scope: CoroutineScope) {
        if (_reminderState.value is McpConnectionState.Connecting) return
        _reminderState.value = McpConnectionState.Connecting
        scope.launch {
            try {
                reminderClient.connect()
                val tools = reminderClient.listTools()
                _reminderState.value = McpConnectionState.Connected(tools = tools)
            } catch (e: Exception) {
                _reminderState.value = McpConnectionState.Error(message = e.message ?: "Unknown error")
            }
        }
    }

    /** Отключиться от Task Server */
    fun disconnectTask() {
        _taskState.value = McpConnectionState.Disconnected
    }

    /** Отключиться от Reminder Server */
    fun disconnectReminder() {
        _reminderState.value = McpConnectionState.Disconnected
    }

    /** Хотя бы один сервер подключён */
    fun isAnyConnected(): Boolean =
        _taskState.value is McpConnectionState.Connected ||
        _reminderState.value is McpConnectionState.Connected

    /**
     * Получить инструменты с обоих серверов в OpenAI-формате.
     * Автоматически строит routing map (tool name -> McpClient).
     */
    fun getOpenAiTools(): List<Tool>? {
        _toolToClient.clear()
        val allTools = mutableListOf<Tool>()
        val ts = _taskState.value
        if (ts is McpConnectionState.Connected) {
            ts.tools.forEach { info ->
                _toolToClient[info.name] = taskClient
                allTools.add(info.toOpenAiTool())
            }
        }
        val rs = _reminderState.value
        if (rs is McpConnectionState.Connected) {
            rs.tools.forEach { info ->
                _toolToClient[info.name] = reminderClient
                allTools.add(info.toOpenAiTool())
            }
        }
        return allTools.ifEmpty { null }
    }

    /**
     * Возвращает инструменты, сгруппированные по серверу.
     * Нужно для динамического построения промпта без хардкода.
     */
    fun getToolsByServer(): List<ServerTools> {
        val result = mutableListOf<ServerTools>()
        val ts = _taskState.value
        if (ts is McpConnectionState.Connected) {
            result.add(ServerTools("tasks", ts.tools, taskClient))
        }
        val rs = _reminderState.value
        if (rs is McpConnectionState.Connected) {
            result.add(ServerTools("reminders", rs.tools, reminderClient))
        }
        return result
    }

    /** Вызвать MCP-инструмент с роутингом по мапе (без хардкода) */
    suspend fun callTool(name: String, args: Map<String, JsonElement>): String {
        val client = _toolToClient[name]
            ?: throw IllegalArgumentException("Unknown tool or server not connected: $name")
        return client.callTool(name, args)
    }

    private fun ToolInfo.toOpenAiTool(): Tool = Tool(
        function = FunctionDef(
            name = name,
            description = description,
            parameters = inputSchema
        )
    )
}