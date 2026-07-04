package com.aichat.core.mcp

import android.content.Context
import androidx.hilt.work.HiltWorker
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import dagger.assisted.Assisted
import dagger.assisted.AssistedInject
import io.ktor.client.HttpClient
import io.ktor.client.request.*
import io.ktor.client.statement.*
import io.ktor.http.*
import kotlinx.serialization.json.*

@HiltWorker
class McpNotificationWorker @AssistedInject constructor(
    @Assisted appContext: Context,
    @Assisted params: WorkerParameters,
    private val httpClient: HttpClient,
    @ReminderServerUrl private val baseUrl: String,
    private val notificationHelper: McpNotificationHelper
) : CoroutineWorker(appContext, params) {

    private val json = Json { ignoreUnknownKeys = true }

    override suspend fun doWork(): Result {
        return try {
            // 1. Получить pending reminders
            val pending = fetchPendingReminders()
            for (r in pending) {
                val title = r.jsonObject["title"]?.jsonPrimitive?.content ?: continue
                val desc = r.jsonObject["description"]?.jsonPrimitive?.contentOrNull
                notificationHelper.showReminder(title, desc)
                ackReminder(r.jsonObject["id"]?.jsonPrimitive?.int ?: continue)
            }

            // 2. Сводка (если давно не показывали)
            val summary = fetchSummary()
            if (summary != null) {
                notificationHelper.showSummary(summary)
            }

            Result.success()
        } catch (e: Exception) {
            Result.retry()
        }
    }

    private suspend fun fetchPendingReminders(): List<JsonElement> {
        return try {
            val resp = httpClient.get("$baseUrl/api/reminders/pending")
            if (resp.status == HttpStatusCode.OK) {
                val body = resp.bodyAsText()
                json.parseToJsonElement(body).jsonArray
            } else emptyList()
        } catch (_: Exception) {
            emptyList()
        }
    }

    private suspend fun ackReminder(id: Int) {
        try {
            httpClient.post("$baseUrl/api/reminders/ack") {
                contentType(ContentType.Application.Json)
                setBody(buildJsonObject { put("reminder_id", JsonPrimitive(id)) })
            }
        } catch (_: Exception) { }
    }

    private suspend fun fetchSummary(): String? {
        return try {
            val resp = httpClient.get("$baseUrl/api/summary")
            if (resp.status == HttpStatusCode.OK) {
                val obj = json.parseToJsonElement(resp.bodyAsText()).jsonObject
                val total = obj["total"]?.jsonPrimitive?.int ?: 0
                val overdue = obj["overdue"]?.jsonPrimitive?.int ?: 0
                val today = obj["today_tasks"]?.jsonPrimitive?.int ?: 0
                "Всего: $total, просрочено: $overdue, на сегодня: $today"
            } else null
        } catch (_: Exception) { null }
    }
}