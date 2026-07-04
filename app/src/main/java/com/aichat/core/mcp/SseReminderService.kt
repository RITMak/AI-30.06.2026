package com.aichat.core.mcp

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.os.Build
import android.os.IBinder
import com.aichat.BuildConfig
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

class SseReminderService : Service() {

    companion object {
        const val CHANNEL_ID = "mcp_sse_service"
        const val NOTIFICATION_ID = 9001
        const val RECONNECT_DELAY_MS = 5000L

        private val _connectionState = MutableStateFlow(false)
        val connectionState: StateFlow<Boolean> = _connectionState.asStateFlow()
    }

    private val scope = CoroutineScope(Dispatchers.IO + Job())
    private var reconnectJob: Job? = null

    override fun onCreate() {
        super.onCreate()
        createChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        startForeground(NOTIFICATION_ID, buildNotification(false))
        startSseConnection()
        return START_STICKY
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onDestroy() {
        scope.cancel()
        _connectionState.value = false
        super.onDestroy()
    }

    private fun startSseConnection() {
        reconnectJob?.cancel()
        reconnectJob = scope.launch {
            while (isActive) {
                try {
                    connectToSse()
                } catch (e: Exception) {
                    // reconnect after delay
                }
                _connectionState.value = false
                updateNotification(false)
                delay(RECONNECT_DELAY_MS)
            }
        }
    }

    private suspend fun connectToSse() {
        val url = "${BuildConfig.REMINDER_SERVER_URL}/events"
        val conn = URL(url).openConnection() as HttpURLConnection
        conn.connectTimeout = 10000
        conn.readTimeout = 0 // infinite for SSE
        conn.setRequestProperty("Accept", "text/event-stream")
        conn.setRequestProperty("Cache-Control", "no-cache")

        conn.connect()

        if (conn.responseCode != 200) {
            conn.disconnect()
            return
        }

        _connectionState.value = true
        updateNotification(true)

        val reader = BufferedReader(InputStreamReader(conn.inputStream, "UTF-8"))

        while (true) {
            val line = reader.readLine() ?: break
            if (line.startsWith("data:")) {
                val data = line.removePrefix("data:").trim()
                if (data.isNotEmpty()) {
                    try {
                        val json = org.json.JSONObject(data)
                        if (json.optString("type") == "reminder_fired") {
                            val task = json.optJSONObject("task")
                            val title = task?.optString("title", "Напоминание") ?: "Напоминание"
                            val desc = task?.optString("description", "") ?: ""
                            McpNotificationHelper(this).showReminder(title, desc)
                        }
                    } catch (_: Exception) { }
                }
            }
        }

        reader.close()
        conn.disconnect()
    }


    private fun createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val channel = NotificationChannel(
                CHANNEL_ID, "MCP SSE",
                NotificationManager.IMPORTANCE_LOW
            ).apply {
                description = "Фоновое SSE-соединение для напоминаний"
            }
            val mgr = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
            mgr.createNotificationChannel(channel)
        }
    }

    private fun buildNotification(connected: Boolean): Notification {
        val title = if (connected) "MCP подключён" else "MCP переподключение..."
        return Notification.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle(title)
            .setContentText("Напоминания в реальном времени")
            .setOngoing(true)
            .build()
    }

    private fun updateNotification(connected: Boolean) {
        val mgr = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
        mgr.notify(NOTIFICATION_ID, buildNotification(connected))
    }
}