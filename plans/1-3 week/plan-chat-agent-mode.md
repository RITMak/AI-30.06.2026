# Chat / Agent Mode — переключение между обычным чатом и FSM-пайплайном

## Проблема
Сейчас каждый чат сразу идёт в FSM-пайплайн (PLANNING → EXECUTION → DONE). Для обычного общения ("как дела?") это выглядит странно — показываются стадии, кнопки подтверждения, маркеры.

## Решение
Добавить переключатель режимов Chat ↔ Agent как в Cursor.
- **Chat** = обычный диалог, никакого FSM
- **Agent** = текущий FSM-пайплайн (PLANNING → EXECUTION → DONE)
- Переключать можно в любой момент
- При переключении Chat → Agent: FSM создаётся, LLM анализирует историю и начинает планирование

---

## 1. `ChatUiState.kt` — добавить флаг

```kotlin
val isAgentMode: Boolean = false
```

---

## 2. `ChatViewModel.kt` — управление режимом

### `loadChatState()` — убрать автосоздание FSM
- Если `chatState` нет в БД → `isAgentMode = false`, FSM-поля в нулях
- Не создавать `ChatStateDomain.initial()` для новых чатов

### `sendMessage()` — передавать chatState по режиму
- `if (!isAgentMode)` → `chatState = null` → `buildStagePrompt()` не вызывается, маркеры не парсятся
- `if (isAgentMode)` → текущая логика (передаём chatState)

### Новый метод `toggleAgentMode()`

**OFF → ON:**
1. Создать `ChatStateDomain.initial(chatId)` в БД
2. `isAgentMode = true`
3. Авто-отправка LLM:
   ```
   "Пользователь включил режим Agent. 
    Проанализируй всю историю диалога и начни планирование задачи. 
    Если задача не очевидна — задай уточняющие вопросы."
   ```
4. Показываем StageChangeBubble "🧠 Этап: Планирование"

**ON → OFF:**
1. Удалить chatState из БД (или сбросить)
2. `isAgentMode = false`
3. Сбросить FSM-поля в UiState
4. Скрыть все stage-индикаторы

---

## 3. `SendMessageUseCase.kt` — минимальные изменения
Уже сейчас `chatState` — nullable. Если `null`:
- `buildStagePrompt()` не вызывается
- FSM-маркеры игнорируются
- UI не получает `fsmStageComplete`, `fsmTargetStage` и т.д.

Флаг `agentMode` добавлять не нужно — используем существующий механизм.

---

## 4. `ChatScreen.kt` — UI переключателя

### TopAppBar subtitle
- **Chat:** `"💬 Chat"`
- **Agent:** `"🤖 Agent · 🧠 Планирование"` (текущая стадия)

### Actions — переключатель
Добавить в `actions` toggle (можно `Switch` с иконками 💬/🤖 или `SegmentedButton`).

### Условный рендеринг
Если `!isAgentMode`:
- Скрыть `StageChangeBubble` при рендере сообщений
- Скрыть `FsmRejectBubble`
- Скрыть `stage_confirm_buttons` и `PlanConfirmButtons`

---

## Визуально

```
┌──────────────────────────────┐
│ ← Model Name          💬 🤖 │  ← switch
│ 💬 Chat                     │  ← subtitle
├──────────────────────────────┤
│                              │
│  ... сообщения ...           │
│                              │
└──────────────────────────────┘
```

После включения Agent:
```
┌──────────────────────────────┐
│ ← Model Name          🤖 💬 │
│ 🤖 Agent · 🧠 Планирование  │
├──────────────────────────────┤
│ 🧠 Этап: Планирование       │
│                              │
│  Ассистент: ...              │
└──────────────────────────────┘
```

---

## Файлы для изменения

1. `features/chat/src/main/java/com/aichat/features/chat/ChatUiState.kt` — добавить `isAgentMode`
2. `features/chat/src/main/java/com/aichat/features/chat/ChatViewModel.kt` — `toggleAgentMode()`, изменить `sendMessage()` и `loadChatState()`
3. `features/chat/src/main/java/com/aichat/features/chat/ChatScreen.kt` — переключатель + условный рендеринг
4. `core/domain/src/main/java/com/aichat/core/domain/usecase/SendMessageUseCase.kt` — проверка, возможно без изменений (уже nullable)