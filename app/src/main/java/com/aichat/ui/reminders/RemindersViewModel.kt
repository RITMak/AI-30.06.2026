package com.aichat.ui.reminders

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.aichat.BuildConfig
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL
import javax.inject.Inject

data class ReminderUi(
    val id: Int,
    val title: String,
    val description: String,
    val scheduledAt: String,
    val fired: Boolean,
    val acked: Boolean
)

@HiltViewModel
class RemindersViewModel @Inject constructor() : ViewModel() {

    private val baseUrl: String = BuildConfig.REMINDER_SERVER_URL

    private val _reminders = MutableStateFlow<List<ReminderUi>>(emptyList())
    val reminders: StateFlow<List<ReminderUi>> = _reminders

    private val _summary = MutableStateFlow<String?>(null)
    val summary: StateFlow<String?> = _summary

    init {
        loadReminders()
    }

    fun loadReminders() {
        viewModelScope.launch(Dispatchers.IO) {
            try {
                val body = httpGet("$baseUrl/api/reminders/pending")
                val arr = JSONArray(body)
                val list = mutableListOf<ReminderUi>()
                for (i in 0 until arr.length()) {
                    list.add(parseReminder(arr.getJSONObject(i)))
                }
                _reminders.value = list
            } catch (_: Exception) { }
        }
    }

    fun loadSummary() {
        viewModelScope.launch(Dispatchers.IO) {
            try {
                val body = httpGet("$baseUrl/api/summary")
                val obj = JSONObject(body)
                val total = obj.optInt("total", 0)
                val overdue = obj.optInt("overdue", 0)
                val today = obj.optInt("today_tasks", 0)
                _summary.value = "Всего: $total, просрочено: $overdue, на сегодня: $today"
            } catch (_: Exception) { }
        }
    }

    fun dismissSummary() {
        _summary.value = null
    }

    private fun httpGet(urlStr: String): String {
        val conn = URL(urlStr).openConnection() as HttpURLConnection
        conn.connectTimeout = 5000
        conn.readTimeout = 5000
        val reader = BufferedReader(InputStreamReader(conn.inputStream, "UTF-8"))
        return reader.readText()
    }

    private fun parseReminder(obj: JSONObject): ReminderUi {
        return ReminderUi(
            id = obj.optInt("id", 0),
            title = obj.optString("title", ""),
            description = obj.optString("description", ""),
            scheduledAt = obj.optString("scheduled_at", ""),
            fired = !obj.isNull("last_fired_at"),
            acked = obj.optBoolean("ack_by_client", false)
        )
    }
}