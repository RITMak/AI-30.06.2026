package com.aichat.core.mcp

import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import io.ktor.client.HttpClient
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
object McpModule {

    @Provides
    @Singleton
    @TaskServerUrl
    fun provideTaskClient(
        httpClient: HttpClient,
        @TaskServerUrl serverUrl: String
    ): McpClient = McpClient(httpClient, serverUrl)

    @Provides
    @Singleton
    @ReminderServerUrl
    fun provideReminderClient(
        httpClient: HttpClient,
        @ReminderServerUrl serverUrl: String
    ): McpClient = McpClient(httpClient, serverUrl)

    @Provides
    @Singleton
    fun provideMcpManager(
        @TaskServerUrl taskClient: McpClient,
        @ReminderServerUrl reminderClient: McpClient
    ): McpManager = McpManager(taskClient, reminderClient)
}