# Task Manager Web — план реализации

> Полностью в браузере: задачи + настройки + чат с LLM

## 1. Цель

Один MCP-сервер с веб-интерфейсом, который позволяет:
- Управлять задачами (create, list, update, delete)
- Настраивать провайдера и модель LLM
- Общаться с AI-агентом через чат
- Всё в браузере, без терминалов

---

## 2. Страницы

| URL | Назначение |
|-----|-----------|
| GET / | Таблица задач (live через SSE) |
| GET /settings | Настройки провайдера/модели |
| GET /chat | Чат с AI-агентом |
| POST /chat | Отправить сообщение в чат |
| POST /mcp | MCP-эндпоинт (для внешних клиентов) |
| GET /events | SSE-уведомления об изменениях |
| GET /api/models | Список моделей от провайдера |

---

## 3. Файлы

| Файл | Роль |
|------|------|
| mcp_server_sse.py | HTTP-сервер: MCP + HTML-страницы + SSE + чат |
| task_store.py | Хранилище задач (in-memory + tasks.json) |
| settings.json | Сохранённые настройки провайдера/модели (gitignored) |
| settings.example.json | Пример настроек без ключей (в репе) |
| tasks.json | Сохранённые задачи (gitignored) |
| .gitignore | Игнор settings.json, tasks.json |

---

## 4. Структура task_store.py

In-memory список задач + автосохранение в tasks.json.

| Метод | Что делает |
|-------|-----------|
| load() | Загрузить tasks.json при старте |
| save() | Сохранить в tasks.json после каждого изменения |
| create(title, description?, priority?) | Создать задачу -> вернуть задачу |
| list(status_filter?, include_deleted?) | Список задач |
| get(task_id) | Одна задача по ID |
| update(task_id, ...) | Обновить поля + записать в changelog |
| delete(task_id) | Soft-delete (status = deleted) |
| hard_delete(task_id) | Полное удаление из списка |

**Статусы:** todo -> in_progress -> done / cancelled / deleted

**Changelog:** хранится в каждой задаче как массив { field, old, new, at }

---

## 5. settings.json

Поля:
- api_keys.DEEPSEEK: ключ DeepSeek
- api_keys.OPENROUTER: ключ OpenRouter
- provider: deepseek | openrouter
- model: название модели
- show_free_only: true/false

.gitignore: settings.json, tasks.json

---

## 6. Чат с LLM (страница /chat)

### Фронт (HTML + JS):
- Поле ввода сообщения
- История сообщений (User + Agent)
- Кнопка отправки
- Стилизация под чат (как в мессенджере)

### Бэк (POST /chat):
1. Получает сообщение пользователя
2. Читает settings.json (провайдер, модель, ключ)
3. Получает список инструментов из task_store
4. Конвертирует в OpenAI-формат tools
5. Шлёт запрос в DeepSeek / OpenRouter + tools
6. Если LLM вернула tool_calls:
   - Выполняет их (create/list/get/update/delete)
   - Отправляет результат обратно в LLM
   - Получает финальный ответ
7. Возвращает ответ пользователю

---

## 7. HTML-дизайн

Одна HTML-страница с тремя вкладками (табы):
1. Задачи - таблица с задачами
2. Настройки - провайдер + модель
3. Чат - сообщения с LLM

Все три вкладки - в одном HTML-файле, встроенном в mcp_server_sse.py.
CSS и JS - тоже встроенные (без внешних зависимостей).

---

## 8. Какие файлы меняем

| Файл | Действие |
|------|----------|
| mcp_server_sse.py | Полный рерайт |
| task_store.py | СОЗДАТЬ |
| settings.example.json | СОЗДАТЬ |
| .gitignore | ДОБАВИТЬ settings.json, tasks.json |
| mcp_server.py | Не меняем (оставляем для совместимости) |

---

## 9. Как запустить

1. Отредактировать settings.json (вставить ключи API)
2. Запустить сервер:
   python mcp_server_sse.py
3. Открыть браузер:
   http://localhost:8080/
4. Всё в браузере: выбираешь модель, смотришь задачи, общаешься с агентом

---

## 10. Потом (если захочется)

- Сохранение истории чата
- Редактирование задач прямо из таблицы (inline edit)
- Темы оформления (светлая/тёмная)
- Поддержка нескольких API-ключей для одного провайдера
- Интеграция с Kotlin-приложением

---

*План составлен: 28.06.2026*
