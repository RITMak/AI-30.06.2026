package com.aichat.di

import com.aichat.BuildConfig
import com.aichat.core.mcp.TaskServerUrl
import com.aichat.core.mcp.ReminderServerUrl
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
object AppModule {

    @Provides
    @Singleton
    @TaskServerUrl
    fun provideTaskServerUrl(): String {
        return BuildConfig.TASK_SERVER_URL
    }

    @Provides
    @Singleton
    @ReminderServerUrl
    fun provideReminderServerUrl(): String {
        return BuildConfig.REMINDER_SERVER_URL
    }
}