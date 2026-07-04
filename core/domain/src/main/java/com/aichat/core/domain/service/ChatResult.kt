package com.aichat.core.domain.service

import com.aichat.core.model.ToolCall

data class ChatResult(
    val fullText: String,
    val totalTokens: Int,
    val promptTokens: Int,
    val completionTokens: Int,
    val costUsd: Double,
    val promptCost: Double = 0.0,
    val completionCost: Double = 0.0,
    val toolCalls: List<ToolCall>? = null  // tool_calls от LLM (если были)
)
