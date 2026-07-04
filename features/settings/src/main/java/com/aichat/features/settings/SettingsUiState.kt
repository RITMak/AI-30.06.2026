package com.aichat.features.settings

import com.aichat.core.mcp.McpConnectionState

data class SettingsUiState(
    val openRouterKey: String = "",
    val deepSeekKey: String = "",
    val appVersion: String = "1.0.0",
    val taskMcpState: McpConnectionState = McpConnectionState.Disconnected,
    val reminderMcpState: McpConnectionState = McpConnectionState.Disconnected,
    val taskMcpEnabled: Boolean = false,
    val reminderMcpEnabled: Boolean = false
)