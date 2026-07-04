package com.aichat

import android.app.Application
import android.content.Intent
import androidx.hilt.work.HiltWorkerFactory
import androidx.work.Configuration
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import com.aichat.core.mcp.McpNotificationHelper
import com.aichat.core.mcp.McpNotificationWorker
import com.aichat.core.mcp.SseReminderService
import dagger.hilt.android.HiltAndroidApp
import java.util.concurrent.TimeUnit
import javax.inject.Inject

@HiltAndroidApp
class AiChatApplication : Application(), Configuration.Provider {

    @Inject
    lateinit var workerFactory: HiltWorkerFactory

    override val workManagerConfiguration: Configuration
        get() = Configuration.Builder()
            .setWorkerFactory(workerFactory)
            .build()

    override fun onCreate() {
        super.onCreate()
        McpNotificationHelper(this).createChannels()
        startSseService()
        startMcpWorker()
    }

    private fun startSseService() {
        val intent = Intent(this, SseReminderService::class.java)
        startForegroundService(intent)
    }

    private fun startMcpWorker() {
        val workRequest = PeriodicWorkRequestBuilder<McpNotificationWorker>(
            15, TimeUnit.MINUTES
        ).build()
        WorkManager.getInstance(this).enqueueUniquePeriodicWork(
            "mcp_reminders",
            ExistingPeriodicWorkPolicy.KEEP,
            workRequest
        )
    }
}