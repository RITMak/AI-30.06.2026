package com.aichat.features.settings

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.aichat.core.data.datastore.SettingsDataStore
import com.aichat.core.database.dao.ChatDao
import com.aichat.core.database.dao.MessageDao
import com.aichat.core.database.dao.ModelDao
import com.aichat.core.mcp.McpConnectionState
import com.aichat.core.mcp.McpManager
import com.aichat.core.mcp.McpSettings
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import javax.inject.Inject

@HiltViewModel
class SettingsViewModel @Inject constructor(
    private val settingsDataStore: SettingsDataStore,
    private val chatDao: ChatDao,
    private val messageDao: MessageDao,
    private val modelDao: ModelDao,
    private val mcpManager: McpManager,
    private val mcpSettings: McpSettings
) : ViewModel() {

    private val _uiState = MutableStateFlow(SettingsUiState())
    val uiState: StateFlow<SettingsUiState> = _uiState.asStateFlow()

    init {
        viewModelScope.launch {
            val openRouterKey = settingsDataStore.openRouterApiKey.first() ?: ""
            val deepSeekKey = settingsDataStore.deepSeekApiKey.first() ?: ""
            val taskEnabled = mcpSettings.taskEnabled.first()
            val reminderEnabled = mcpSettings.reminderEnabled.first()
            _uiState.value = _uiState.value.copy(
                openRouterKey = openRouterKey,
                deepSeekKey = deepSeekKey,
                taskMcpEnabled = taskEnabled,
                reminderMcpEnabled = reminderEnabled
            )

            // Следим за состоянием Task Server
            launch {
                mcpManager.taskState.collect { state ->
                    _uiState.value = _uiState.value.copy(taskMcpState = state)
                }
            }

            // Следим за состоянием Reminder Server
            launch {
                mcpManager.reminderState.collect { state ->
                    _uiState.value = _uiState.value.copy(reminderMcpState = state)
                }
            }

            // Если Task был включён — подключаем
            if (taskEnabled) {
                mcpManager.connectTask(viewModelScope)
            }

            // Если Reminder был включён — подключаем
            if (reminderEnabled) {
                mcpManager.connectReminder(viewModelScope)
            }
        }
    }

    fun saveOpenRouterKey(key: String) {
        viewModelScope.launch {
            settingsDataStore.saveOpenRouterApiKey(key)
            _uiState.value = _uiState.value.copy(openRouterKey = key)
        }
    }

    fun saveDeepSeekKey(key: String) {
        viewModelScope.launch {
            settingsDataStore.saveDeepSeekApiKey(key)
            _uiState.value = _uiState.value.copy(deepSeekKey = key)
        }
    }

    fun clearHistory() {
        viewModelScope.launch {
            chatDao.deleteAllChats()
            modelDao.deleteAllModels()
        }
    }

    // === MCP Task Server ===

    fun toggleTaskMcp() {
        viewModelScope.launch {
            val current = _uiState.value.taskMcpEnabled
            val newValue = !current
            mcpSettings.setTaskEnabled(newValue)
            _uiState.value = _uiState.value.copy(taskMcpEnabled = newValue)

            if (newValue) {
                mcpManager.connectTask(viewModelScope)
            } else {
                mcpManager.disconnectTask()
            }
        }
    }

    fun reconnectTaskMcp() {
        mcpManager.disconnectTask()
        mcpManager.connectTask(viewModelScope)
    }

    // === MCP Reminder Server ===

    fun toggleReminderMcp() {
        viewModelScope.launch {
            val current = _uiState.value.reminderMcpEnabled
            val newValue = !current
            mcpSettings.setReminderEnabled(newValue)
            _uiState.value = _uiState.value.copy(reminderMcpEnabled = newValue)

            if (newValue) {
                mcpManager.connectReminder(viewModelScope)
            } else {
                mcpManager.disconnectReminder()
            }
        }
    }

    fun reconnectReminderMcp() {
        mcpManager.disconnectReminder()
        mcpManager.connectReminder(viewModelScope)
    }
}