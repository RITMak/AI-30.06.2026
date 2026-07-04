package com.aichat.core.mcp

import io.ktor.client.HttpClient
import io.ktor.client.request.*
import io.ktor.client.statement.*
import io.ktor.http.*
import kotlinx.serialization.json.*
class McpClient(
    private val httpClient: HttpClient,
    private val baseUrl: String
) {
    private val json = Json { ignoreUnknownKeys = true }
    private var requestId = 1

    /** Выполняет initialize handshake */
    suspend fun connect() {
        sendRequest("initialize", buildJsonObject {
            put("protocolVersion", JsonPrimitive("2024-11-05"))
            put("capabilities", JsonObject(emptyMap()))
            put("clientInfo", buildJsonObject {
                put("name", JsonPrimitive("AiChat"))
                put("version", JsonPrimitive("1.0.0"))
            })
        })
        sendNotification("notifications/initialized", JsonObject(emptyMap()))
    }

    /** Получить список инструментов */
    suspend fun listTools(): List<ToolInfo> {
        val response = sendRequest("tools/list", JsonObject(emptyMap()))
        val toolsArray = response.result?.get("tools")?.jsonArray ?: return emptyList()
        return json.decodeFromJsonElement(toolsArray)
    }

    /** Вызвать инструмент */
    suspend fun callTool(name: String, arguments: Map<String, JsonElement>): String {
        val response = sendRequest("tools/call", buildJsonObject {
            put("name", JsonPrimitive(name))
            put("arguments", JsonObject(arguments))
        })
        val content = response.result?.get("content")?.jsonArray?.firstOrNull()
        return content?.jsonObject?.get("text")?.jsonPrimitive?.content ?: ""
    }

    /** Закрыть HTTP-соединение */
    fun close() {
        httpClient.close()
    }

    private suspend fun sendRequest(method: String, params: JsonObject): JsonRpcResponse {
        val id = requestId++
        val body = httpClient.post("$baseUrl/mcp") {
            contentType(ContentType.Application.Json)
            setBody(JsonRpcRequest(id = id, method = method, params = params))
        }.bodyAsText()
        return json.decodeFromString(body)
    }

    private suspend fun sendNotification(method: String, params: JsonObject) {
        httpClient.post("$baseUrl/mcp") {
            contentType(ContentType.Application.Json)
            setBody(JsonRpcRequest(id = 0, method = method, params = params))
        }
    }
}
