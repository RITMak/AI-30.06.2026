package com.aichat.features.settings

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ArrowBack
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import com.aichat.core.mcp.McpConnectionState

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsScreen(
    onBack: () -> Unit,
    onClearHistory: () -> Unit = {},
    viewModel: SettingsViewModel = hiltViewModel()
) {
    val uiState by viewModel.uiState.collectAsState()
    var openRouterKey by remember(uiState.openRouterKey) { mutableStateOf(uiState.openRouterKey) }
    var deepSeekKey by remember(uiState.deepSeekKey) { mutableStateOf(uiState.deepSeekKey) }

    Scaffold(
        topBar = {
            TopAppBar(
                title = { Text("Settings") },
                navigationIcon = {
                    IconButton(onClick = onBack) {
                        Icon(Icons.Default.ArrowBack, contentDescription = "Back")
                    }
                }
            )
        }
    ) { paddingValues ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(paddingValues)
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            // ── MCP Servers ──
            Text(
                text = "MCP Servers",
                style = MaterialTheme.typography.titleMedium
            )

            // Task Server card
            McpServerCard(
                label = "Task Server",
                state = uiState.taskMcpState,
                enabled = uiState.taskMcpEnabled,
                onToggle = { viewModel.toggleTaskMcp() },
                onReconnect = { viewModel.reconnectTaskMcp() }
            )

            // Reminder Server card
            McpServerCard(
                label = "Reminder Server",
                state = uiState.reminderMcpState,
                enabled = uiState.reminderMcpEnabled,
                onToggle = { viewModel.toggleReminderMcp() },
                onReconnect = { viewModel.reconnectReminderMcp() }
            )

            HorizontalDivider()

            // ── API Keys ──
            Text(
                text = "API Keys",
                style = MaterialTheme.typography.titleMedium
            )

            OutlinedTextField(
                value = openRouterKey,
                onValueChange = {
                    openRouterKey = it
                    viewModel.saveOpenRouterKey(it)
                },
                label = { Text("OpenRouter API Key") },
                modifier = Modifier.fillMaxWidth(),
                singleLine = true,
                keyboardOptions = KeyboardOptions.Default
            )

            OutlinedTextField(
                value = deepSeekKey,
                onValueChange = {
                    deepSeekKey = it
                    viewModel.saveDeepSeekKey(it)
                },
                label = { Text("DeepSeek API Key") },
                modifier = Modifier.fillMaxWidth(),
                singleLine = true,
                keyboardOptions = KeyboardOptions.Default
            )

            HorizontalDivider()

            // ── Data ──
            Text(
                text = "Data",
                style = MaterialTheme.typography.titleMedium
            )

            Button(
                onClick = {
                    viewModel.clearHistory()
                    onClearHistory()
                },
                colors = ButtonDefaults.buttonColors(
                    containerColor = MaterialTheme.colorScheme.error
                ),
                modifier = Modifier.fillMaxWidth()
            ) {
                Text("Clear history")
            }

            HorizontalDivider()

            // ── About ──
            Text(
                text = "About",
                style = MaterialTheme.typography.titleMedium
            )

            Text(
                text = "AiChat v",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

@Composable
private fun McpServerCard(
    label: String,
    state: McpConnectionState,
    enabled: Boolean,
    onToggle: () -> Unit,
    onReconnect: () -> Unit
) {
    Card(
        modifier = Modifier.fillMaxWidth(),
        colors = CardDefaults.cardColors(
            containerColor = MaterialTheme.colorScheme.surfaceVariant
        )
    ) {
        Column(modifier = Modifier.padding(12.dp)) {
            // Label + Switch row
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column {
                    Text(
                        text = label,
                        style = MaterialTheme.typography.titleSmall
                    )
                    Text(
                        text = "Enabled",
                        style = MaterialTheme.typography.bodyLarge
                    )
                }
                Switch(checked = enabled, onCheckedChange = { onToggle() })
            }

            Spacer(modifier = Modifier.height(8.dp))

            // Status indicator
            val (statusColor, statusText) = when (state) {
                is McpConnectionState.Disconnected -> Color.Gray to "Disconnected"
                is McpConnectionState.Connecting -> Color(0xFFFFA726) to "Connecting..."
                is McpConnectionState.Connected -> Color(0xFF4CAF50) to "Connected"
                is McpConnectionState.Error -> Color(0xFFF44336) to "Error: ${state.message}"
            }

            Row(verticalAlignment = Alignment.CenterVertically) {
                Canvas(modifier = Modifier.size(12.dp)) {
                    drawCircle(statusColor)
                }
                Spacer(modifier = Modifier.width(8.dp))
                Text(
                    text = statusText,
                    style = MaterialTheme.typography.bodyMedium,
                    color = statusColor
                )
            }

            // Tools list or reconnect button
            if (state is McpConnectionState.Connected && state.tools.isNotEmpty()) {
                Spacer(modifier = Modifier.height(8.dp))
                Text(
                    text = "Tools:",
                    style = MaterialTheme.typography.labelMedium
                )
                state.tools.forEach { tool ->
                    Text(
                        text = "  - ${tool.name}: ${tool.description}",
                        style = MaterialTheme.typography.bodySmall
                    )
                }
            }

            if (state is McpConnectionState.Error) {
                Spacer(modifier = Modifier.height(8.dp))
                Button(
                    onClick = onReconnect,
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Icon(Icons.Default.Refresh, contentDescription = null)
                    Spacer(modifier = Modifier.width(8.dp))
                    Text("Retry")
                }
            }
        }
    }
}