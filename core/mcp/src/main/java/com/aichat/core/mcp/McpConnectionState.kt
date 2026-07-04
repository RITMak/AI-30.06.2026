package com.aichat.core.mcp

sealed interface McpConnectionState {
    data object Disconnected : McpConnectionState
    data object Connecting : McpConnectionState
    data class Connected(val tools: List<ToolInfo>) : McpConnectionState
    data class Error(val message: String) : McpConnectionState
}