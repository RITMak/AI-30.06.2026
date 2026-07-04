# Plan: MCP Task Manager Server

## 1. Цель

Создать MCP-сервер для управления задачами (Task Manager) с mock API, веб-интерфейсом в реальном времени (SSE) и интеграцией с AI-агентом (DeepSeek/OpenRouter) через function calling.

---

## 2. Статусы задачи

| Статус | Описание |
|--------|----------|
| todo | Создана, ждёт выполнения |
| in_progress | В работе |
| done | Выполнена |
| cancelled | Отменена |
| deleted | Мягкое удаление (не показывается в списке по умолчанию) |

- delete_task = soft-delete (статус -> deleted)
- hard_delete_task = полное удаление из памяти
- Параметр include_deleted=true у list_tasks показывает удалённые

---

## 3. Инструменты MCP

| Инструмент | Метод | Параметры | Назначение |
|-----------|-------|----------|-----------|
| create | tools/call | title (str, req), description (str, opt), priority (enum: low/medium/high, opt) | Создать задачу |
| list | tools/call | status_filter (str, opt), include_deleted (bool, opt) | Список задач |
| get | tools/call | task_id (int, req) | Детали задачи |
| update | tools/call | task_id (int, req), title (str, opt), description (str, opt), status (str, opt), priority (str, opt) | Обновить поля + changelog |
| delete | tools/call | task_id (int, req) | Soft-delete |
| hard_delete | tools/call | task_id (int, req) | Полное удаление |

**Короткие имена** без лишней воды в описаниях - экономим токены.

---

## 4. Data Model (в памяти + tasks.json)

JSON объект задачи:
- id: int
- title: string
- description: string
- priority: low | medium | high
- status: todo | in_progress | done | cancelled | deleted
- created_at: datetime string
- changelog: массив { field, old, new, at }
- tasks.json: автосохранение после каждого изменения, загрузка при старте

---

## 5. Changelog (история изменений)

- Хранится в JSON как часть объекта задачи
- В HTML показывается как кнопка "История" - раскрывающийся список
- Для компактности можно хранить в TOML-формате (но JSON для MCP)

---

## 6. Архитектура (что и как меняем)

### 6.1. mcp_server.py (stdin/stdout)
- Полный рерайт: убрать hello/add/get_time
- Добавить in-memory TaskStore + tasks.json (автосохранение)
- Инструменты: create, list, get, update, delete, hard_delete
- Описания инструментов - короткие (экономия токенов)
- Changelog при каждом изменении

### 6.2. mcp_server_sse.py (HTTP/SSE)
- Полный рерайт: убрать hello/add/get_time
- Добавить in-memory TaskStore + tasks.json (автосохранение)
- Общий task_store.py для двух серверов
- Инструменты: create, list, get, update, delete, hard_delete
- GET / - отдаёт HTML-страницу с таблицей задач
- SSE-уведомления всем открытым браузерам при изменениях
- HTML с цветовой кодировкой статусов + кнопка История

### 6.3. task_store.py (НОВЫЙ - общее хранилище)
- In-memory список задач
- Загрузка/сохранение tasks.json
- Методы: create, list, get, update, delete, hard_delete
- Уведомление SSE через callback

### 6.4. mcp_client.py (Python Client)
- Добавить метод call_tool(name, arguments)
- Добавить демо-сценарий: подключиться -> создать задачу -> получить список -> обновить статус

### 6.5. mcp_agent_demo.py (НОВЫЙ)
- Демо AI-агента, который использует MCP-инструменты
- Получает список инструментов из MCP
- Вызывает DeepSeek/OpenRouter API с tools
- Обрабатывает tool_calls
- Возвращает результат пользователю

### 6.6. core/mcp/ (Kotlin) - следующий этап
- DeepSeekProvider.chat() - добавить параметр tools, передавать в API
- Обрабатывать tool_calls в ответе
- Вызывать McpClient.callTool() при запросе от модели
- SendMessageUseCase - оркестрация цикла tool calling

---

## 7. Интеграция с LLM (function calling)

DeepSeek и OpenRouter поддерживают OpenAI-совместимое function calling.

Цикл:
1. Получить инструменты из MCP (list_tools)
2. Сконвертировать в OpenAI-формат tools
3. Отправить запрос в LLM + tools
4. LLM отвечает tool_calls или текстом
5. Если tool_calls -> выполнить через MCP (call_tool)
6. Результат отправить обратно в LLM
7. LLM даёт финальный ответ пользователю

---

## 8. Экономия токенов

- Короткие имена инструментов: create вместо create_task
- Минимальные description без воды
- Параллельные tool_calls (одна LLM-итерация - несколько вызовов)
- Опционально: TOML-формат для changelog (компактнее JSON)

---

## 9. Как запустить и проверить

### Терминал 1: MCP-сервер (SSE)

python mcp_server_sse.py

### Браузер: открыть http://localhost:8080/
Видна таблица задач (пустая).

### Терминал 2: демо-клиент (прямые вызовы MCP)

python mcp_client.py
Создаёт задачу -> обновляет -> показывает результат.
Браузер автоматически обновляется через SSE.

### Терминал 3: AI-агент (демо с LLM)

python mcp_agent_demo.py
Агент получает инструменты, вызывает LLM, LLM решает вызвать create/list/update.

---

## 10. Что улучшить потом

- Поддержка нескольких пользователей
- Добавить теги / категории для задач
- Прикрутить Яндекс.Трекер / Notion / GitHub Issues как реальный API
- Интегрировать в Kotlin-приложение (DeepSeekProvider)
- Поиск по задачам (полнотекстовый)
- Deadline для задач

---

*План составлен: 28.06.2026*
