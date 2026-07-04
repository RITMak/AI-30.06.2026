package com.aichat.core.mcp

import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class McpNotificationHelper @Inject constructor(
    private val context: Context
) {
    companion object {
        const val CHANNEL_REMINDERS = "mcp_reminders"
        const val CHANNEL_SUMMARY = "mcp_summary"
        const val NOTIFICATION_ID_REMINDER = 1001
        const val NOTIFICATION_ID_SUMMARY = 1002
    }

    fun createChannels() {
        val channels = listOf(
            NotificationChannel(
                CHANNEL_REMINDERS, "Напоминания",
                NotificationManager.IMPORTANCE_HIGH
            ).apply {
                description = "Уведомления о сработавших напоминаниях"
            },
            NotificationChannel(
                CHANNEL_SUMMARY, "Сводки",
                NotificationManager.IMPORTANCE_DEFAULT
            ).apply {
                description = "Ежедневные сводки задач"
            }
        )
        val mgr = context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        channels.forEach { mgr.createNotificationChannel(it) }
    }

    fun showReminder(title: String, description: String?) {
        val notification = NotificationCompat.Builder(context, CHANNEL_REMINDERS)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle("🔔 $title")
            .setContentText(description ?: "Напоминание")
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setAutoCancel(true)
            .build()
        try {
            NotificationManagerCompat.from(context).notify(
                NOTIFICATION_ID_REMINDER + title.hashCode(),
                notification
            )
        } catch (_: SecurityException) {
            // no POST_NOTIFICATIONS permission
        }
    }

    fun showSummary(summaryText: String) {
        val notification = NotificationCompat.Builder(context, CHANNEL_SUMMARY)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle("📊 Сводка задач")
            .setContentText(summaryText)
            .setStyle(NotificationCompat.BigTextStyle().bigText(summaryText))
            .setPriority(NotificationCompat.PRIORITY_DEFAULT)
            .setAutoCancel(true)
            .build()
        try {
            NotificationManagerCompat.from(context).notify(NOTIFICATION_ID_SUMMARY, notification)
        } catch (_: SecurityException) {
            // no POST_NOTIFICATIONS permission
        }
    }
}