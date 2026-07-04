package com.aichat.features.chat

import android.app.DownloadManager
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.util.Log
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.aichat.core.data.datastore.SettingsDataStore
import dagger.hilt.android.qualifiers.ApplicationContext
import com.aichat.core.domain.model.ApiCallException
import com.aichat.core.domain.model.AuthException
import com.aichat.core.domain.model.ChatDomain
import com.aichat.core.domain.model.ChatStage
import com.aichat.core.domain.model.ChatStateDomain
import com.aichat.core.domain.model.MessageDomain
import com.aichat.core.domain.model.NetworkException
import com.aichat.core.domain.model.RateLimitException
import com.aichat.core.domain.repository.ChatRepository
import com.aichat.core.domain.repository.ChatStateRepository
import com.aichat.core.domain.repository.ContextSettingsRepository
import com.aichat.core.domain.repository.LongTermMemoryRepository
import com.aichat.core.domain.repository.MessageRepository
import com.aichat.core.domain.repository.ModelRepository
import com.aichat.core.domain.repository.StageSummaryRepository
import com.aichat.core.domain.repository.WorkingMemoryRepository
import com.aichat.core.domain.model.StageSummary
import com.aichat.core.domain.usecase.MemoryContext
import com.aichat.core.domain.usecase.SendMessageUseCase
import com.aichat.core.mcp.McpManager
import com.aichat.core.mcp.McpSettings
import com.aichat.core.mcp.McpConnectionState
import com.aichat.core.model.AiProvider
import kotlinx.serialization.json.*
import kotlinx.serialization.encodeToString
import kotlinx.serialization.Serializable
import com.aichat.core.model.MessageType
import com.aichat.core.model.Role
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.UUID
import javax.inject.Inject

    @HiltViewModel
    class ChatViewModel @Inject constructor(
        private val chatRepository: ChatRepository,
        private val messageRepository: MessageRepository,
        private val modelRepository: ModelRepository,
        private val sendMessageUseCase: SendMessageUseCase,
        private val settingsDataStore: SettingsDataStore,
        private val contextSettingsRepository: ContextSettingsRepository,
        private val workingMemoryRepository: WorkingMemoryRepository,
        private val longTermMemoryRepository: LongTermMemoryRepository,
        private val chatStateRepository: ChatStateRepository,
        private val stageSummaryRepository: StageSummaryRepository,
        private val mcpManager: McpManager,
        private val mcpSettings: McpSettings,
        @ApplicationContext private val appContext: Context
    ) : ViewModel() {

        init {
            viewModelScope.launch {
                val taskEnabled = mcpSettings.taskEnabled.first()
                val reminderEnabled = mcpSettings.reminderEnabled.first()
                if (taskEnabled) {
                    Log.d("ChatViewModel", ">>> Task MCP was enabled, connecting...")
                    mcpManager.connectTask(viewModelScope)
                }
                if (reminderEnabled) {
                    Log.d("ChatViewModel", ">>> Reminder MCP was enabled, connecting...")
                    mcpManager.connectReminder(viewModelScope)
                }
            }
        }

        private val _uiState = MutableStateFlow(ChatUiState())
        val uiState: StateFlow<ChatUiState> = _uiState.asStateFlow()

        private var currentChat: ChatDomain? = null
        private var userMessageText: String = ""
        private var observeMessagesJob: Job? = null
        private var currentChatId: String? = null
        private var currentTaskNumber: Int = 0

        fun loadChat(chatId: String) {
            currentChatId = chatId
            viewModelScope.launch {
                val chat = chatRepository.getChatById(chatId) ?: return@launch
                currentChat = chat

                val cachedModels = modelRepository.getModels(chat.provider)
                val modelForChat = cachedModels.find { it.id == chat.modelId }
                val modelName = modelForChat?.name ?: chat.modelId
                val contextLimit = modelForChat?.contextLength ?: 0

                _uiState.value = _uiState.value.copy(
                    modelName = modelName,
                    contextLimit = contextLimit
                )

                // Load summary settings
                val contextSettings = contextSettingsRepository.getSettings(chatId)
                if (contextSettings != null) {
                    _uiState.value = _uiState.value.copy(
                        summaryEvery = contextSettings.summaryEvery
                    )
                }

                // Load memory context
                val wmId = chat.workingMemoryId
                if (wmId != null) {
                    val workingMemory = workingMemoryRepository.getById(wmId)
                    if (workingMemory != null) {
                        _uiState.value = _uiState.value.copy(
                            taskName = workingMemory.title
                        )
                    }
                }

                // Load long-term memory (user info) for current profile
                val longTermMemories = longTermMemoryRepository.getByProfileId(chat.profileId).first()
                _uiState.value = _uiState.value.copy(
                    userInfo = longTermMemories.map { Pair(it.key, it.value) }
                )

                // Load FSM state — do NOT auto-create, only if exists (user may have switched to agent before)
                loadChatState(chatId)

                // Load messages
                observeMessages(chatId)
            }
        }

        private suspend fun loadChatState(chatId: String) {
            val state = chatStateRepository.get(chatId)
            if (state != null) {
                // FSM state exists — user had Agent mode before
                _uiState.value = _uiState.value.copy(
                    isAgentMode = true,
                    currentStage = state.stage,
                    currentStep = state.step,
                    totalSteps = state.totalSteps,
                    subStage = state.subStage,
                    subStagesTotal = state.subStagesTotal,
                    subStageLabel = state.subStageLabel,
                    planConfirmed = state.planConfirmed,
                    planProposedCount = state.planProposedCount,
                    hasStageCompleteMarker = state.hasStageCompleteMarker,
                    firstUserQuery = state.firstUserQuery,
                    planningResult = state.planningResult,
                    executionResult = state.executionResult
                )
                currentTaskNumber = stageSummaryRepository.getMaxTaskNumber(chatId) + 1
            } else {
                // No FSM state — default to Chat mode
                _uiState.value = _uiState.value.copy(
                    isAgentMode = false,
                    currentStage = ChatStage.PLANNING,
                    currentStep = 0,
                    totalSteps = 0,
                    subStage = 0,
                    subStagesTotal = 0,
                    subStageLabel = "",
                    planConfirmed = false,
                    planProposedCount = 0,
                    hasStageCompleteMarker = false,
                    firstUserQuery = "",
                    planningResult = "",
                    executionResult = ""
                )
                currentTaskNumber = 1
            }
        }

    private fun observeMessages(chatId: String) {
        observeMessagesJob?.cancel()
        observeMessagesJob = viewModelScope.launch {
            messageRepository.getMessagesByChatId(chatId).collect { messages ->
                val totalTokens = messages.sumOf { it.totalTokens }
                val totalCost = messages.sumOf { it.costUsd }

                _uiState.value = _uiState.value.copy(
                    messages = messages,
                    totalTokens = totalTokens,
                    totalCost = totalCost
                )
            }
        }
    }

    fun updateMessageText(text: String) {
        userMessageText = text
    }

    /**
     * Toggle between Chat mode and Agent (FSM) mode.
     * Chat → Agent: creates FSM state, LLM analyzes history and starts planning.
     * Agent → Chat: deletes FSM state, hides stage indicators.
     */
    fun toggleAgentMode() {
        val chatId = currentChatId ?: return
        val currentIsAgent = _uiState.value.isAgentMode
        viewModelScope.launch {
            if (currentIsAgent) {
                // Agent → Chat: delete FSM state
                chatStateRepository.delete(chatId)
                _uiState.value = _uiState.value.copy(
                    isAgentMode = false,
                    currentStage = ChatStage.PLANNING,
                    currentStep = 0,
                    totalSteps = 0,
                    subStage = 0,
                    subStagesTotal = 0,
                    subStageLabel = "",
                    planConfirmed = false,
                    planProposedCount = 0,
                    hasStageCompleteMarker = false,
                    showStageConfirm = null,
                    firstUserQuery = "",
                    planningResult = "",
                    executionResult = ""
                )
            } else {
                // Chat → Agent: create FSM state
                val state = ChatStateDomain.initial(chatId)
                chatStateRepository.upsert(state)
                _uiState.value = _uiState.value.copy(
                    isAgentMode = true,
                    currentStage = ChatStage.PLANNING,
                    currentStep = 0,
                    totalSteps = 0,
                    subStage = 0,
                    subStagesTotal = 0,
                    subStageLabel = "",
                    planConfirmed = false,
                    planProposedCount = 0,
                    hasStageCompleteMarker = false,
                    firstUserQuery = "",
                    planningResult = "",
                    executionResult = ""
                )

                // Insert stage change bubble
                val stageMsg = MessageDomain(
                    id = UUID.randomUUID().toString(),
                    chatId = chatId,
                    role = Role.SYSTEM,
                    messageType = MessageType.STAGE_CHANGE,
                    text = "🧠 Этап: Планирование"
                )
                messageRepository.insertMessage(stageMsg)

                // Auto-send: tell LLM to analyze history and start planning
                val history = messageRepository.getMessagesByChatId(chatId).first()
                val existingMessages = history.filter { it.role == Role.USER || it.role == Role.ASSISTANT }
                if (existingMessages.isNotEmpty()) {
                    userMessageText = "Пользователь включил режим Agent. Проанализируй всю историю диалога и начни планирование задачи. Если задача не очевидна — задай уточняющие вопросы."
                    sendMessage()
                }
            }
        }
    }

    fun sendMessage() {
        val text = userMessageText.trim()
        if (text.isEmpty() || currentChat == null) return

        val chat = currentChat!!
        val isAgent = _uiState.value.isAgentMode
        _uiState.value = _uiState.value.copy(
            isLoading = true,
            error = null,
            streamingText = null,
            showStageConfirm = null,
            hasStageCompleteMarker = false,
            llmTransitionRejectedMessage = null,
            subStageTransitionRejectedMessage = null
        )
        userMessageText = ""

        // Save first user query for FSM stage prompts (only in Agent mode)
        val chatId = chat.id
        if (isAgent && _uiState.value.firstUserQuery.isEmpty() && _uiState.value.currentStage == ChatStage.PLANNING) {
            viewModelScope.launch {
                val currentState = chatStateRepository.get(chatId)
                if (currentState != null && currentState.firstUserQuery.isEmpty()) {
                    val updatedState = currentState.copy(firstUserQuery = text)
                    chatStateRepository.upsert(updatedState)
                    _uiState.value = _uiState.value.copy(firstUserQuery = text)
                }
            }
        }

        viewModelScope.launch {
            try {
                // Generate chat title from first message if still default
                val currentTitle = chatRepository.getChatById(chat.id)?.title
                if (currentTitle == "New Chat") {
                    val title = text.take(50).replace("\n", " ")
                    chatRepository.updateChatTitle(chat.id, title)
                }

                // Load messages history
                val history = messageRepository.getMessagesByChatId(chat.id).first()

                // Get custom API key from settings
                val customApiKey = when (chat.provider) {
                    AiProvider.OPENROUTER -> settingsDataStore.openRouterApiKey.first() ?: ""
                    AiProvider.DEEPSEEK -> settingsDataStore.deepSeekApiKey.first() ?: ""
                }

                // Build memory context from current state
                val memoryContext = MemoryContext(
                    taskName = _uiState.value.taskName,
                    userInfo = _uiState.value.userInfo
                )

                // Build current FSM state — null in Chat mode, actual state in Agent mode
                val cs = _uiState.value
                val chatState = if (isAgent) {
                    ChatStateDomain(
                        chatId = chat.id,
                        stage = cs.currentStage,
                        subStage = cs.subStage,
                        subStagesTotal = cs.subStagesTotal,
                        subStageLabel = cs.subStageLabel,
                        step = cs.currentStep,
                        totalSteps = cs.totalSteps,
                        planConfirmed = cs.planConfirmed,
                        planProposedCount = cs.planProposedCount,
                        firstUserQuery = cs.firstUserQuery,
                        planningResult = cs.planningResult,
                        executionResult = cs.executionResult
                    )
                } else null

                // In Agent mode: if current stage is DONE and user sends a new prompt → switch to PLANNING
                if (isAgent && _uiState.value.currentStage == ChatStage.DONE) {
                    chatStateRepository.setStage(chat.id, ChatStage.PLANNING)
                    _uiState.value = _uiState.value.copy(
                        currentStage = ChatStage.PLANNING,
                        currentStep = 0,
                        subStage = 0,
                        subStagesTotal = 0,
                        subStageLabel = "",
                        planConfirmed = false,
                        showStageConfirm = null,
                        hasStageCompleteMarker = false
                    )
                    chatStateRepository.setStep(chat.id, 0)
                    currentTaskNumber = stageSummaryRepository.getMaxTaskNumber(chat.id) + 1
                }

                // Load stage summaries for context (only in Agent mode)
                val stageSummaries = if (isAgent) stageSummaryRepository.getByChatId(chat.id) else emptyList()

                // Get MCP tools if any server is connected
                val mcpConnected = mcpManager.isAnyConnected()
                Log.d("ChatViewModel", ">>> MCP connected=$mcpConnected task=${mcpManager.taskState.value} reminder=${mcpManager.reminderState.value}")
                val mcpTools = if (mcpConnected) {
                    val tools = mcpManager.getOpenAiTools()
                    Log.d("ChatViewModel", ">>> MCP tools=${tools?.size}")
                    tools
                } else {
                    Log.d("ChatViewModel", ">>> MCP not connected, no tools")
                    null
                }

                // Send request — useCase inserts user message into DB, returns result
                val result = sendMessageUseCase(
                    chatId = chat.id,
                    text = text,
                    provider = chat.provider,
                    modelId = chat.modelId,
                    messagesHistory = history,
                    customApiKey = customApiKey,
                    memoryContext = memoryContext,
                    chatState = chatState,
                    stageSummaries = stageSummaries,
                    tools = mcpTools
                )

                // --- Process FSM markers (only in Agent mode) ---
                if (isAgent) {
                    processFsmMarkers(chat.id, result)
                }

                // Insert rejected transition messages if any
                val rejectedLlm = result.fsmLlmTransitionRejected
                if (rejectedLlm != null) {
                    val rejectedMsg = MessageDomain(
                        id = UUID.randomUUID().toString(),
                        chatId = chat.id,
                        role = Role.SYSTEM,
                        messageType = MessageType.FSM_REJECT,
                        text = rejectedLlm
                    )
                    messageRepository.insertMessage(rejectedMsg)
                }

                val rejectedSubStage = result.fsmSubStageTransitionRejected
                if (rejectedSubStage != null) {
                    val rejectedMsg = MessageDomain(
                        id = UUID.randomUUID().toString(),
                        chatId = chat.id,
                        role = Role.SYSTEM,
                        messageType = MessageType.FSM_REJECT,
                        text = rejectedSubStage
                    )
                    messageRepository.insertMessage(rejectedMsg)
                }

                // Update total tokens and cost (assistant message only)
                val assMsg = result.assistantMessage
                val s = _uiState.value
                _uiState.value = _uiState.value.copy(
                    totalTokens = s.totalTokens + assMsg.totalTokens,
                    totalCost = s.totalCost + assMsg.costUsd
                )

                // Streaming animation
                val fullText = assMsg.text
                _uiState.value = _uiState.value.copy(isLoading = false, streamingText = "")

                for (i in fullText.indices) {
                    val partial = fullText.substring(0, i + 1)
                    _uiState.value = _uiState.value.copy(streamingText = partial)
                    delay(25)
                }

                // Done — insert assistant message into DB, then clear streaming
                messageRepository.insertMessage(result.assistantMessage)
                _uiState.value = _uiState.value.copy(streamingText = null)

            } catch (e: AuthException) {
                Log.e("ChatViewModel", "sendMessage auth error", e)
                _uiState.value = _uiState.value.copy(
                    isLoading = false,
                    streamingText = null,
                    error = "❌ Неверный API ключ"
                )
            } catch (e: RateLimitException) {
                Log.e("ChatViewModel", "sendMessage rate limited", e)
                _uiState.value = _uiState.value.copy(
                    isLoading = false,
                    streamingText = null,
                    error = "⏳ Превышен лимит запросов, подождите"
                )
            } catch (e: ApiCallException) {
                Log.e("ChatViewModel", "sendMessage api error: ${e.statusCode}", e)
                _uiState.value = _uiState.value.copy(
                    isLoading = false,
                    streamingText = null,
                    error = "⚠️ Ошибка сервера: ${e.message}"
                )
            } catch (e: NetworkException) {
                Log.e("ChatViewModel", "sendMessage network error", e)
                _uiState.value = _uiState.value.copy(
                    isLoading = false,
                    streamingText = null,
                    error = "🌐 Нет соединения с сервером"
                )
            } catch (e: Exception) {
                Log.e("ChatViewModel", "sendMessage failed", e)
                _uiState.value = _uiState.value.copy(
                    isLoading = false,
                    streamingText = null,
                    error = "❓ Неизвестная ошибка: ${e.message}"
                )
            }
        }
    }

    private suspend fun generateStageSummary(chatId: String, stage: ChatStage) {
        // Placeholder — summary generation requires providerService
    }

    private suspend fun processFsmMarkers(chatId: String, result: com.aichat.core.domain.usecase.SendMessageResult) {
        var updated = _uiState.value.copy(
            hasStageCompleteMarker = result.fsmStageComplete,
            llmTransitionRejectedMessage = result.fsmLlmTransitionRejected,
            subStageTransitionRejectedMessage = result.fsmSubStageTransitionRejected
        )

        var dbProposedCount = updated.planProposedCount

        // Process stage complete — show confirm dialog and increment planProposedCount
        if (result.fsmStageComplete) {
            val confirmInfo = buildStageConfirmInfo(updated.currentStage, result.fsmTargetStage)
            updated = updated.copy(showStageConfirm = confirmInfo)

            // Increment planProposedCount if plan not confirmed
            if (!updated.planConfirmed) {
                dbProposedCount = updated.planProposedCount + 1
                updated = updated.copy(planProposedCount = dbProposedCount)
            }
        }

        // Save state to DB
        val currentState = chatStateRepository.get(chatId)
        if (currentState != null) {
            val updatedState = currentState.copy(
                hasStageCompleteMarker = result.fsmStageComplete,
                planProposedCount = dbProposedCount
            )
            chatStateRepository.upsert(updatedState)
        }

        if (updated.planConfirmed) {
            // Steps advance ONLY if plan confirmed

            // Process subStage markers
            val parsedSubStagesTotal = result.fsmSubStagesTotal
            if (parsedSubStagesTotal != null) {
                updated = updated.copy(subStagesTotal = parsedSubStagesTotal)
            }

            val parsedSubStage = result.fsmSubStage
            if (parsedSubStage != null) {
                // subStage is 1-based in marker, 0-based internally
                val newSubStage = parsedSubStage - 1
                updated = updated.copy(subStage = newSubStage)
            }

            val parsedSubStageLabel = result.fsmSubStageLabel
            if (parsedSubStageLabel != null) {
                updated = updated.copy(subStageLabel = parsedSubStageLabel)
            }
        } else {
            // Plan not confirmed — save only subStagesTotal and subStageLabel
            // (needed for displaying plan structure), but do NOT advance subStage
            val parsedSubStagesTotal = result.fsmSubStagesTotal
            if (parsedSubStagesTotal != null) {
                updated = updated.copy(subStagesTotal = parsedSubStagesTotal)
            }

            val parsedSubStageLabel = result.fsmSubStageLabel
            if (parsedSubStageLabel != null) {
                updated = updated.copy(subStageLabel = parsedSubStageLabel)
            }
        }

        _uiState.value = updated
    }

    private fun buildStageConfirmInfo(
        currentStage: ChatStage,
        targetStage: ChatStage?
    ): StageConfirmInfo? {
        val target = targetStage ?: when (currentStage) {
            ChatStage.PLANNING -> ChatStage.EXECUTION
            ChatStage.EXECUTION -> ChatStage.DONE
            ChatStage.DONE -> ChatStage.EXECUTION // reopen
        }

        val (confirm, reject) = when (currentStage) {
            ChatStage.PLANNING -> "✅ Приступить к выполнению" to "🔄 Продолжить уточнение"
            ChatStage.EXECUTION -> "✅ Завершить задачу" to "🔄 Нужно ещё доработать"
            ChatStage.DONE -> "🔄 Вернуться к выполнению" to "❌ Нет, спасибо"
        }

        return StageConfirmInfo(
            currentStage = currentStage,
            targetStage = target,
            confirmLabel = confirm,
            rejectLabel = reject
        )
    }

    private fun buildStageChangeText(targetStage: ChatStage): String {
        return when (targetStage) {
            ChatStage.PLANNING -> "🧠 Этап: Планирование"
            ChatStage.EXECUTION -> "⚡ Этап: Выполнение"
            ChatStage.DONE -> "🎉 Этап: Завершено"
        }
    }

    fun confirmStageTransition() {
        val confirmInfo = _uiState.value.showStageConfirm ?: return
        val chatId = currentChatId ?: return

        viewModelScope.launch {
            // 0. Get last assistant message text to save as stage result
            val messages = messageRepository.getMessagesByChatId(chatId).first()
            val lastAssistantMessage = messages.lastOrNull { it.role == Role.ASSISTANT }
            val lastAssistantText = lastAssistantMessage?.text ?: ""

            // 1. Insert stage change bubble
            val stageText = buildStageChangeText(confirmInfo.targetStage)
            val stageMessage = MessageDomain(
                id = UUID.randomUUID().toString(),
                chatId = chatId,
                role = Role.SYSTEM,
                messageType = MessageType.STAGE_CHANGE,
                text = stageText,
                textClean = ""
            )
            messageRepository.insertMessage(stageMessage)

            // 2. Update stage in DB — reset subStage + planConfirmed for new stage
            // Also save stage result for prompt context
            val currentState = chatStateRepository.get(chatId) ?: return@launch

            val newState = currentState.copy(
                stage = confirmInfo.targetStage,
                step = 0,
                planConfirmed = false,
                hasStageCompleteMarker = false,
                planningResult = if (confirmInfo.targetStage == ChatStage.EXECUTION) lastAssistantText else currentState.planningResult,
                executionResult = if (confirmInfo.targetStage == ChatStage.DONE) lastAssistantText else currentState.executionResult
            )
            chatStateRepository.upsert(newState)

            // 3. Update UI
            _uiState.value = _uiState.value.copy(
                currentStage = confirmInfo.targetStage,
                currentStep = 0,
                subStage = 0,
                subStagesTotal = 0,
                subStageLabel = "",
                planConfirmed = false,
                showStageConfirm = null,
                hasStageCompleteMarker = false,
                planningResult = if (confirmInfo.targetStage == ChatStage.EXECUTION) lastAssistantText else _uiState.value.planningResult,
                executionResult = if (confirmInfo.targetStage == ChatStage.DONE) lastAssistantText else _uiState.value.executionResult
            )

            // 4. Auto-send to LLM for the next stage
            autoSendStage(confirmInfo.currentStage, confirmInfo.targetStage)
        }
    }

    /**
     * Called when user clicks "✅ Приступить" on the pre-plan stage.
     * Sets planConfirmed=true so LLM starts working through sub-stages.
     */
    fun confirmPlan() {
        val chatId = currentChatId ?: return
        viewModelScope.launch {
            val currentState = chatStateRepository.get(chatId) ?: return@launch
            val newState = currentState.copy(
                planConfirmed = true,
                hasStageCompleteMarker = false
            )
            chatStateRepository.upsert(newState)

            _uiState.value = _uiState.value.copy(
                planConfirmed = true,
                showStageConfirm = null,
                hasStageCompleteMarker = false
            )

            // Отправляем "План утверждён" — LLM начинает sub-stage 0
            userMessageText = "План утверждён"
            sendMessage()
        }
    }

    fun repeatStage() {
        val chatId = currentChatId ?: return
        viewModelScope.launch {
            val currentState = chatStateRepository.get(chatId) ?: return@launch
            val newState = currentState.copy(
                subStage = 0,
                planConfirmed = false,
                hasStageCompleteMarker = false
            )
            chatStateRepository.upsert(newState)

            _uiState.value = _uiState.value.copy(
                currentStep = 0,
                subStage = 0,
                planConfirmed = false,
                showStageConfirm = null,
                hasStageCompleteMarker = false
            )

            userMessageText = "Повторить этап"
            sendMessage()
        }
    }
    fun rejectStageTransition() {
        val confirmInfo = _uiState.value.showStageConfirm ?: return

        // DONE → just hide buttons, wait for user message
        if (confirmInfo.currentStage == ChatStage.DONE) {
            _uiState.value = _uiState.value.copy(
                showStageConfirm = null,
                hasStageCompleteMarker = false
            )
            return
        }

        val chatId = currentChatId ?: return

        // Hide buttons — user will type clarification manually
        _uiState.value = _uiState.value.copy(
            showStageConfirm = null,
            hasStageCompleteMarker = false
        )

        // Auto-send clarification message
        viewModelScope.launch {
            autoSendStage(confirmInfo.currentStage, confirmInfo.currentStage)
        }
    }

    private fun autoSendStage(currentStage: ChatStage, targetStage: ChatStage) {
        val triggerText = when {
            currentStage == ChatStage.PLANNING && targetStage == ChatStage.EXECUTION -> "Начинаю выполнение задачи"
            currentStage == ChatStage.EXECUTION && targetStage == ChatStage.DONE -> "Задача выполнена"
            currentStage == ChatStage.DONE && targetStage == ChatStage.EXECUTION -> "Продолжаю выполнение"
            currentStage == ChatStage.PLANNING && targetStage == ChatStage.PLANNING -> "Продолжить уточнение"
            currentStage == ChatStage.EXECUTION && targetStage == ChatStage.EXECUTION -> "Нужна доработка"
            currentStage == ChatStage.DONE && targetStage == ChatStage.DONE -> ""  // просто убрать кнопки
            else -> return
        }
        if (triggerText.isEmpty()) return
        userMessageText = triggerText
        sendMessage()
    }

    fun updateSummaryEvery(summaryEvery: Int) {
        val chatId = currentChat?.id ?: return
        viewModelScope.launch {
            val settings = com.aichat.core.domain.model.ContextSettingsDomain(
                chatId = chatId,
                summaryEvery = summaryEvery
            )
            contextSettingsRepository.upsertSettings(settings)
            _uiState.value = _uiState.value.copy(
                summaryEvery = summaryEvery
            )
        }
    }

    // ── MCP Tool Chain Pipeline ──
    private val _pipelineResult = MutableStateFlow<PipelineResult?>(null)
    val pipelineResult: StateFlow<PipelineResult?> = _pipelineResult.asStateFlow()

    data class PipelineResult(
        val query: String,
        val found: Int,
        val summary: String,
        val rawContent: String,
        val downloadUrl: String,
        val chainStatus: String,
        val savedPath: String = "",
        val savedUri: String = ""
    )

    data class SaveResult(val path: String, val uriString: String)

    /** Save bytes to device Downloads/AiChat/, return URI for opening */
    private fun saveBytesToDownloads(filename: String, bytes: ByteArray): SaveResult? {
        return if (Build.VERSION.SDK_INT >= 29) {
            val values = ContentValues().apply {
                put(MediaStore.Downloads.DISPLAY_NAME, filename)
                put(MediaStore.Downloads.RELATIVE_PATH, "${Environment.DIRECTORY_DOWNLOADS}/AiChat")
                put(MediaStore.Downloads.MIME_TYPE, "application/json")
                put(MediaStore.Downloads.IS_PENDING, 1)
            }
            val resolver = appContext.contentResolver
            val uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
            if (uri != null) {
                resolver.openOutputStream(uri)?.use { it.write(bytes) }
                values.clear()
                values.put(MediaStore.Downloads.IS_PENDING, 0)
                resolver.update(uri, values, null, null)
                val path = "/Download/AiChat/$filename"
                Log.d("ChatViewModel", "MediaStore: $uri path=$path")
                SaveResult(path, uri.toString())
            } else null
        } else {
            val dir = java.io.File(
                Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS),
                "AiChat"
            )
            dir.mkdirs()
            val file = java.io.File(dir, filename)
            file.writeBytes(bytes)
            val path = file.absolutePath
            Log.d("ChatViewModel", "File: $path")
            SaveResult(path, "") // no URI for <9, use file path
        }
    }

    /** Open the last saved pipeline file */
    fun openSavedPipelineFile() {
        val pr = _pipelineResult.value ?: return
        val uri = if (pr.savedUri.isNotEmpty()) Uri.parse(pr.savedUri)
                  else Uri.parse("file://${pr.savedPath}")
        val intent = Intent(Intent.ACTION_VIEW).apply {
            setDataAndType(uri, "application/json")
            flags = Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK
        }
        try { appContext.startActivity(intent) }
        catch (e: Exception) { Log.e("ChatViewModel", "open failed", e) }
    }

    /** Save pipeline content locally and update UI with path */
    fun downloadPipelineFile(filename: String, content: String) {
        val bytes = content.toByteArray(Charsets.UTF_8)
        try {
            val saved = saveBytesToDownloads(filename, bytes)
            if (saved != null) {
                val cur = _pipelineResult.value
                if (cur != null) {
                    _pipelineResult.value = cur.copy(
                        savedPath = saved.path,
                        savedUri = saved.uriString
                    )
                }
            }
        } catch (e: Exception) {
            Log.e("ChatViewModel", "save failed", e)
            try {
                val fallback = java.io.File(appContext.cacheDir, filename)
                fallback.writeBytes(bytes)
                val cur = _pipelineResult.value
                if (cur != null) {
                    _pipelineResult.value = cur.copy(
                        savedPath = fallback.absolutePath,
                        savedUri = ""
                    )
                }
            } catch (e2: Exception) {
                Log.e("ChatViewModel", "fallback also failed", e2)
            }
        }
    }

    fun runSearchPipeline(query: String) {
        viewModelScope.launch {
            try {
                _pipelineResult.value = null
                val args = buildJsonObject {
                    put("query", query)
                    put("format", "detailed")
                    put("filename", JsonNull)
                }
                val response = mcpManager.callTool("run_search_pipeline", args)
                val responseObj = Json.parseToJsonElement(response).jsonObject
                val content = responseObj["content"]?.jsonArray
                val text = content?.firstOrNull()?.jsonObject?.get("text")?.jsonPrimitive?.content
                    ?: response  // fallback — raw string from McpClient.callTool
                // Try to parse as JSON if the client returns {"search":...,"summary":...}
                val data = try { Json.parseToJsonElement(text).jsonObject } catch (_: Exception) { null }
                if (data != null) {
                    val search = data["search"]?.jsonArray ?: JsonArray(emptyList())
                    val summary = data["summary"]?.jsonObject
                    val downloadUrl = data["download_url"]?.jsonPrimitive?.content ?: ""
                    val chainStatus = data["chain_status"]?.jsonPrimitive?.content ?: "error"
                    _pipelineResult.value = PipelineResult(
                        query = query,
                        found = search.size,
                        summary = summary?.get("summary")?.jsonPrimitive?.content ?: "No summary",
                        rawContent = text,
                        downloadUrl = downloadUrl,
                        chainStatus = chainStatus
                    )
                } else {
                    _pipelineResult.value = PipelineResult(
                        query = query, found = 0, summary = text.take(200),
                        rawContent = text, downloadUrl = "", chainStatus = "raw"
                    )
                }
            } catch (e: Exception) {
                Log.e("ChatViewModel", "pipeline failed", e)
                _pipelineResult.value = PipelineResult(
                    query = query, found = 0, summary = "Error: ${e.message}",
                    rawContent = "", downloadUrl = "", chainStatus = "error"
                )
            }
        }
    }
}
