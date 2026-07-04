package com.aichat.core.domain.service

import com.aichat.core.domain.model.MessageDomain
import com.aichat.core.model.AiProvider
import com.aichat.core.model.Tool

interface AiProviderService {
    val providerType: AiProvider

    suspend fun chat(
        apiKey: String,
        modelId: String,
        messages: List<MessageDomain>,
        tools: List<Tool>? = null
    ): ChatResult
}
