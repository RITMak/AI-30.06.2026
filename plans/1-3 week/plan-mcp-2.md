# План MCP — Вариант Б (SSE-сервер на ПК + Android-клиент)

## Цель
- Поднять MCP-сервер на ПК как HTTP-сервер с SSE-транспортом
- Написать MCP-клиент на Kotlin в Android-приложении
- Телефон подключается к серверу на ПК по Wi-Fi

## Архитектура

```
┌── Android телефон (Wi-Fi) ──┐       ┌────── ПК ──────┐
│                              │       │                │
│  AiChat приложение           │ HTTP  │  mcp_server.py │
│  ┌──────────────────┐        │◄─────►│  (aiohttp +    │
│  │ :core:mcp        │        │  SSE  │   SSE)         │
│  │ McpClient (Ktor) │        │       │  порт 8080     │
│  └──────────────────┘        │       │                │
└──────────────────────────────┘       └────────────────┘
```

---

## 📁 secrets.properties — адрес сервера

Адрес MCP-сервера **не хардкодим**, а храним в `secrets.properties` (уже используется для API-ключей).

### Файл `secrets.properties` (уже дополнен)
```properties
OPENROUTER_API_KEY=sk-or-v1-...
DEEPSEEK_API_KEY=sk-...

# MCP Server (Вариант Б)
LOCAL_SERVER_URL=http://192.168.1.100:8080
```

### Как узнать свой IP (команда в PowerShell)
```powershell
ipconfig
# → IPv4-адрес: 192.168.1.X  (ваш локальный IP)
```

**Примеры адреса:**
| Ваш IP | Значение в secrets.properties |
|--------|------------------------------|
| `192.168.1.100` | `http://192.168.1.100:8080` |
| `192.168.0.50` | `http://192.168.0.50:8080` |
| `172.20.10.5` | `http://172.20.10.5:8080` |

### Как IP попадает в Android-приложение

```
secrets.properties  →  app/build.gradle.kts (buildConfigField)  →  BuildConfig.LOCAL_SERVER_URL
                                                                           ↓
                                                              AppModule (предоставляет через Hilt)
                                                                           ↓
                                                              @McpServerUrl String  →  McpClient
```

---

## 1. MCP-сервер на ПК (Python + aiohttp + SSE)

### Зависимости
```bash
pip install aiohttp
```

### Файл: `mcp_server_sse.py`

### Как работает MCP через SSE
1. Клиент открывает SSE-соединение: `GET /mcp`
   - Сервер создаёт сессию, отправляет `session_id` через SSE
2. Клиент отправляет JSON-RPC: `POST /mcp?session_id=...`
   - Сервер обрабатывает, отправляет ответ через SSE

### Инструменты (те же):
- `hello(name)` — приветствие
- `add(a, b)` — сложение
- `get_time()` — текущее время

### API сервера
| Метод | Путь | Описание |
|-------|------|---------|
| GET | `/mcp` | Открыть SSE-сессию |
| POST | `/mcp?session_id=...` | Отправить JSON-RPC запрос |
| GET | `/health` | Проверка, что сервер жив |

---

## 2. Изменения в существующем `app/build.gradle.kts`

Добавить в секцию `defaultConfig`:
```kotlin
buildConfigField(
    "String",
    "LOCAL_SERVER_URL",
    "\"${secrets.getProperty("LOCAL_SERVER_URL", "http://localhost:8080")}\""
)
```

---

## 3. Новый Android-модуль `:core:mcp`

### Файлы модуля
```
core/mcp/
├── build.gradle.kts
└── src/main/java/com/aichat/core/mcp/
    ├── McpQualifier.kt    — аннотация @McpServerUrl
    ├── McpModels.kt       — data-классы для JSON-RPC
    ├── McpClient.kt       — MCP-клиент
    └── McpModule.kt       — Hilt DI модуль (ждёт URL от :app)
```

---

### `build.gradle.kts` модуля
```kotlin
plugins {
    alias(libs.plugins.android.library)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.serialization)
}

android {
    namespace = "com.aichat.core.mcp"
    compileSdk = 35
    defaultConfig { minSdk = 26 }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}

dependencies {
    implementation(libs.ktor.client.core)
    implementation(libs.ktor.client.okhttp)
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.kotlinx.coroutines.core)
    implementation(libs.javax.inject)
    implementation(libs.hilt.android)         // ← нужно добавить
}
```

> Hilt надо добавить в зависимости модуля, т.к. McpModule использует Hilt-аннотации.
> В `libs.versions.toml` уже есть `hilt-android`.

---

### `McpQualifier.kt` — чтобы Hilt не путал String

```kotlin
package com.aichat.core.mcp

import javax.inject.Qualifier

@Qualifier
@Retention(AnnotationRetention.BINARY)
annotation class McpServerUrl
```

Зачем: в проекте много `String` (apiKey, url...). Hilt не знает, какую String куда вставлять.
Аннотация @McpServerUrl — это как "наклейка": "эта String именно для URL сервера".

---

### `McpModels.kt` — JSON-RPC модели

```kotlin
package com.aichat.core.mcp

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject

@Serializable
data class JsonRpcRequest(
    val jsonrpc: String = "2.0",
    val id: Int,
    val method: String,
    val params: JsonObject = JsonObject(emptyMap())
)

@Serializable
data class JsonRpcResponse(
    val jsonrpc: String,
    val id: Int? = null,
    val result: JsonObject? = null,
    val error: JsonRpcError? = null
)

@Serializable
data class JsonRpcError(
    val code: Int,
    val message: String
)

@Serializable
data class ToolInfo(
    val name: String,
    val description: String = "",
    val inputSchema: JsonObject = JsonObject(emptyMap())
)
```

---

### `McpClient.kt` — MCP-клиент

```kotlin
package com.aichat.core.mcp

import io.ktor.client.HttpClient
import io.ktor.client.request.*
import io.ktor.client.statement.*
import io.ktor.http.*
import kotlinx.serialization.json.*
import javax.inject.Inject

class McpClient @Inject constructor(
    private val httpClient: HttpClient,
    @McpServerUrl private val baseUrl: String   // ← Hilt поймёт какую String вставить
) {
    private val json = Json { ignoreUnknownKeys = true }
    private var requestId = 1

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

    suspend fun listTools(): List<ToolInfo> {
        val response = sendRequest("tools/list", JsonObject(emptyMap()))
        val toolsArray = response.result?.get("tools")?.jsonArray ?: return emptyList()
        return json.decodeFromJsonElement(toolsArray)
    }

    suspend fun callTool(name: String, arguments: Map<String, JsonElement>): String {
        val response = sendRequest("tools/call", buildJsonObject {
            put("name", JsonPrimitive(name))
            put("arguments", JsonObject(arguments))
        })
        val content = response.result?.get("content")?.jsonArray?.firstOrNull()
        return content?.jsonObject?.get("text")?.jsonPrimitive?.content ?: ""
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
```

---

### `McpModule.kt` — Hilt DI (говорит "дайте мне URL, я сделаю клиент")

```kotlin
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
    fun provideMcpClient(
        httpClient: HttpClient,
        @McpServerUrl serverUrl: String   // ← ждёт String с наклейкой @McpServerUrl
    ): McpClient = McpClient(httpClient, serverUrl)
}
```

---

## 4. Изменения в модуле `:app` — предоставить URL через AppModule

### Новый файл `app/src/.../di/AppModule.kt`

```kotlin
package com.aichat.di

import com.aichat.BuildConfig
import com.aichat.core.mcp.McpServerUrl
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
    @McpServerUrl                              // ← наклеиваем метку
    fun provideMcpServerUrl(): String {
        return BuildConfig.LOCAL_SERVER_URL    // ← читаем из BuildConfig
    }
}
```

Теперь Hilt соберёт цепочку:
1. AppModule предоставляет `String` с @McpServerUrl
2. McpModule просит `String` с @McpServerUrl
3. Hilt соединяет → McpClient получает URL

Никакого хардкода. URL живёт в secrets.properties → BuildConfig → Hilt → McpClient.

---

## 5. Подключение модуля в проект

### `settings.gradle.kts`
```kotlin
include(":core:mcp")
```

### `app/build.gradle.kts`
```kotlin
dependencies {
    // ...
    implementation(project(":core:mcp"))
}
```

---

## 6. Использование в приложении (пример)

```kotlin
// Любая ViewModel (или экран) просто получает McpClient через Hilt
@HiltViewModel
class McpViewModel @Inject constructor(
    private val mcpClient: McpClient
) : ViewModel() {

    fun loadTools() {
        viewModelScope.launch {
            mcpClient.connect()
            val tools = mcpClient.listTools()
            // tools — список инструментов с сервера
        }
    }
}
```

---

## 7. Тестирование

### На ПК: запустить сервер
```bash
py mcp_server_sse.py
# Окно терминала:
# ========================================
#   MCP Server (SSE) запущен!
#   http://192.168.1.100:8080/health
# ========================================
# [12:30:01] ← POST /mcp (initialize)
# [12:30:05] ← POST /mcp (tools/list)
```

### Проверить из браузера на ПК:
- `http://localhost:8080/health` → `{"status":"ok"}`

### На Android:
- Телефон и ПК в одной Wi-Fi сети
- Открыть экран с MCP-инструментами
- Список инструментов отображается

---

## 8. Безопасность

⚠️ Сервер открыт на всех интерфейсах (`0.0.0.0`).
- Любое устройство в Wi-Fi сети может подключиться
- **Не использовать в продакшене без HTTPS + аутентификации**
- Для тестирования: запускать только когда нужно, выключать после

---

## 9. Что нужно знать

- **IP вашего ПК** — команда `ipconfig` → IPv4-адрес
- **IP не меняется** от включения/выключения VPN
- **Порт 8080** не должен быть занят
- **Телефон и ПК** — в одной Wi-Fi сети
- **URL хранится** в `secrets.properties` → `BuildConfig.LOCAL_SERVER_URL` → Hilt (@McpServerUrl)

---

## Шаги выполнения

1. `pip install aiohttp`
2. Создать `mcp_server_sse.py`
3. Запустить сервер, проверить curl
4. Создать модуль `:core:mcp` с файлами:
   - `build.gradle.kts`
   - `McpQualifier.kt`
   - `McpModels.kt`
   - `McpClient.kt`
   - `McpModule.kt`
5. Добавить `LOCAL_SERVER_URL` buildConfigField в `app/build.gradle.kts`
6. Создать `AppModule.kt` в `:app`
7. Подключить `:core:mcp` в `settings.gradle.kts` и `app/build.gradle.kts`
8. Запустить приложение на телефоне, проверить
