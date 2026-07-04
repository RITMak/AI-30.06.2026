package com.aichat.core.mcp

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.preferencesDataStore
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map
import javax.inject.Inject
import javax.inject.Singleton

private val Context.mcpDataStore: DataStore<Preferences> by preferencesDataStore(name = "mcp_settings")

@Singleton
class McpSettings @Inject constructor(
    @ApplicationContext private val context: Context
) {
    companion object {
        private val KEY_TASK_ENABLED = booleanPreferencesKey("mcp_task_enabled")
        private val KEY_REMINDER_ENABLED = booleanPreferencesKey("mcp_reminder_enabled")
    }

    val taskEnabled: Flow<Boolean> = context.mcpDataStore.data.map { it[KEY_TASK_ENABLED] ?: false }
    val reminderEnabled: Flow<Boolean> = context.mcpDataStore.data.map { it[KEY_REMINDER_ENABLED] ?: false }

    suspend fun setTaskEnabled(enabled: Boolean) {
        context.mcpDataStore.edit { it[KEY_TASK_ENABLED] = enabled }
    }

    suspend fun setReminderEnabled(enabled: Boolean) {
        context.mcpDataStore.edit { it[KEY_REMINDER_ENABLED] = enabled }
    }

}