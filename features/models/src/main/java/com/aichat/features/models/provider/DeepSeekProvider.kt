package com.aichat.features.models.provider

import android.util.Log
import com.aichat.core.domain.model.AiError
import com.aichat.core.domain.model.MessageDomain
import com.aichat.core.domain.repository.ModelRepository
import com.aichat.core.domain.service.AiProviderService
import com.aichat.core.domain.service.ChatResult
import com.aichat.core.model.AiProvider
import com.aichat.core.model.MessageType
import com.aichat.core.model.Role
import com.aichat.core.model.Tool
import com.aichat.core.model.ToolCall
import com.aichat.core.domain.model.NetworkException
import com.aichat.core.network.ApiException
import com.aichat.core.network.AiApiClient
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import javax.inject.Inject
import javax.inject.Named
import javax.inject.Singleton

@Serializable
data class DeepSeekMessage(
    val role: String? = null,
    val content: String? = null,
    @SerialName("tool_calls") val toolCalls: List<ToolCall>? = null,
    @SerialName("tool_call_id") val toolCallId: String? = null
)

@Serializable
data class DeepSeekChatRequest(
    val model: String,
    val messages: List<DeepSeekMessage>,
    val tools: List<Tool>? = null,
    @SerialName("tool_choice") val toolChoice: String? = null,
    val stream: Boolean = false
)

@Serializable
data class PromptTokensDetails(
    @SerialName("cached_tokens") val cachedTokens: Int = 0
)

@Serializable
data class CompletionTokensDetails(
    @SerialName("reasoning_tokens") val reasoningTokens: Int = 0
)

@Serializable
data class DeepSeekUsage(
    @SerialName("prompt_tokens") val promptTokens: Int = 0,
    @SerialName("completion_tokens") val completionTokens: Int = 0,
    @SerialName("total_tokens") val totalTokens: Int = 0,
    @SerialName("prompt_tokens_details") val promptTokensDetails: PromptTokensDetails? = null,
    @SerialName("completion_tokens_details") val completionTokensDetails: CompletionTokensDetails? = null
)

@Serializable
data class DeepSeekChoice(
    val index: Int = 0,
    val message: DeepSeekMessage? = null,
    @SerialName("finish_reason") val finishReason: String? = null
)

@Serializable
data class DeepSeekErrorInfo(
    val message: String? = null,
    val type: String? = null
)

@Serializable
data class DeepSeekChatResponse(
    val id: String = "",
    val choices: List<DeepSeekChoice> = emptyList(),
    val usage: DeepSeekUsage? = null,
    val error: DeepSeekErrorInfo? = null
)

@Serializable
data class DeepSeekModelInfo(
    val id: String,
    val owned_by: String = ""
)

@Serializable
data class DeepSeekModelsResponse(
    val data: List<DeepSeekModelInfo> = emptyList()
)

private const val BASE_URL = "https://api.deepseek.com/v1"

// V4 pricing per 1M tokens
private data class V4Pricing(
    val inputMiss: Double,
    val cacheHit: Double,
    val output: Double
)

private val FLASH_PRICING = V4Pricing(
    inputMiss = 0.14 / 1_000_000,
    cacheHit = 0.0028 / 1_000_000,
    output = 0.28 / 1_000_000
)

private val PRO_PRICING = V4Pricing(
    inputMiss = 0.435 / 1_000_000,
    cacheHit = 0.003625 / 1_000_000,
    output = 0.87 / 1_000_000
)

@Singleton
class DeepSeekProvider @Inject constructor(
    private val apiClient: AiApiClient,
    private val json: Json,
    private val modelRepository: ModelRepository,
    @Named("deepseek_default_key") private val defaultApiKey: String
) : AiProviderService {

    override val providerType: AiProvider = AiProvider.DEEPSEEK

    override suspend fun chat(
        apiKey: String,
        modelId: String,
        messages: List<MessageDomain>,
        tools: List<Tool>?
    ): ChatResult {
        val effectiveApiKey = apiKey.ifBlank { defaultApiKey }
        val requestMessages = messages
            .filter { it.messageType != MessageType.SUMMARY && it.messageType != MessageType.STAGE_CHANGE }
            .map { msg ->
            DeepSeekMessage(
                role = when (msg.role) {
                    Role.USER -> "user"
                    Role.ASSISTANT -> "assistant"
                    Role.SYSTEM -> "system"
                    Role.TOOL -> "tool"
                },
                content = msg.text,
                toolCalls = msg.toolCallsStr?.let {
                    try {
                        json.decodeFromString(ListSerializer(ToolCall.serializer()), it)
                    } catch (e: Exception) {
                        Log.w("DeepSeekProvider", ">>> failed to parse toolCallsStr: ${e.message}")
                        null
                    }
                },
                toolCallId = msg.toolCallId
            )
        }

        // DeepSeek v4: tool_choice "auto" sometimes fails, use "required" instead
        val requestTools = if (tools != null && tools.isNotEmpty()) {
            // Clone tools to avoid mutating input
            tools.map { it.copy() }
        } else null

        val request = DeepSeekChatRequest(
            model = modelId,
            messages = requestMessages,
            tools = requestTools,
            toolChoice = if (requestTools != null) "auto" else null,
            stream = false
        )

        Log.d("DeepSeekProvider", ">>> request model=$modelId messages=${requestMessages.size} tools=${requestTools?.size} toolChoice=${request.toolChoice}")
        val jsonStr = json.encodeToString(DeepSeekChatRequest.serializer(), request)
        jsonStr.chunked(3000).forEachIndexed { i, chunk ->
            Log.d("DeepSeekProvider", ">>> request JSON part${i + 1}: $chunk")
        }

        var response: String
        try {
            response = apiClient.postChatRequest(
                url = "$BASE_URL/chat/completions",
                apiKey = effectiveApiKey,
                body = request
            )
        } catch (e: ApiException) {
            if (e.statusCode == 400 && requestTools != null) {
                Log.w("DeepSeekProvider", ">>> 400 with tools, retrying without tools")
                Log.e("DeepSeekProvider", ">>> 400 body: ${e.responseBody}")
                val retryRequest = DeepSeekChatRequest(
                    model = modelId,
                    messages = requestMessages,
                    tools = null,
                    toolChoice = null,
                    stream = false
                )
                Log.w("DeepSeekProvider", ">>> retrying WITHOUT tools, toolChoice=null")
                response = apiClient.postChatRequest(
                    url = "$BASE_URL/chat/completions",
                    apiKey = effectiveApiKey,
                    body = retryRequest
                )
            } else {
                throwDeepSeekError(e.statusCode, e.responseBody)
                throw e
            }
        } catch (e: NetworkException) {
            throw e
        } catch (e: Exception) {
            throw NetworkException(e)
        }

        val parsed = json.decodeFromString<DeepSeekChatResponse>(response)

        // Check API error in response body
        if (parsed.error != null) {
            val errMsg = parsed.error.message ?: "Unknown DeepSeek API error"
            val errType = parsed.error.type ?: ""
            Log.e("DeepSeekProvider", "API error: $errMsg (type=$errType)")
            throw resolveDeepSeekError(errType, errMsg)
        }

        val firstChoice = parsed.choices.firstOrNull()
        val fullText = firstChoice?.message?.content ?: ""
        val toolCalls = firstChoice?.message?.toolCalls
        val usage = parsed.usage ?: DeepSeekUsage()

        // Determine pricing based on modelId
        val pricing = when {
            modelId.lowercase().contains("flash") -> FLASH_PRICING
            modelId.lowercase().contains("pro") -> PRO_PRICING
            else -> FLASH_PRICING // fallback
        }

        val cached = usage.promptTokensDetails?.cachedTokens ?: 0
        val reasoning = usage.completionTokensDetails?.reasoningTokens ?: 0

        val regularInputTokens = usage.promptTokens - cached
        val regularOutputTokens = usage.completionTokens - reasoning

        val inputCost = regularInputTokens * pricing.inputMiss
        val cacheCost = cached * pricing.cacheHit
        val reasoningCost = reasoning * pricing.inputMiss
        val outputCost = regularOutputTokens * pricing.output

        val costUsd = inputCost + cacheCost + reasoningCost + outputCost
        val promptCost = inputCost + cacheCost + reasoningCost
        val completionCost = outputCost

        return ChatResult(
            fullText = fullText,
            totalTokens = usage.totalTokens,
            promptTokens = usage.promptTokens,
            completionTokens = usage.completionTokens,
            costUsd = costUsd,
            promptCost = promptCost,
            completionCost = completionCost,
            toolCalls = toolCalls
        )
    }

    private fun throwDeepSeekError(statusCode: Int, body: String) {
        val message = "DeepSeek HTTP $statusCode"
        Log.e("DeepSeekProvider", "API error: status=$statusCode body=${body.take(2000)}")
        when (statusCode) {
            401, 403 -> throw com.aichat.core.domain.model.AuthException(message)
            429 -> throw com.aichat.core.domain.model.RateLimitException(30000L)
            else -> throw com.aichat.core.domain.model.ApiCallException(statusCode, "DeepSeek HTTP $statusCode: $body")
        }
    }

    private fun resolveDeepSeekError(type: String, message: String): Exception {
        return when {
            type.contains("auth", ignoreCase = true) || type.contains("invalid", ignoreCase = true) ->
                com.aichat.core.domain.model.AuthException(message)
            type.contains("rate", ignoreCase = true) || type.contains("limit", ignoreCase = true) ->
                com.aichat.core.domain.model.RateLimitException(30000L)
            else -> com.aichat.core.domain.model.ApiCallException(0, message)
        }
    }
}