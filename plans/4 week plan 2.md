# План: RAG-агент + сравнение качества (4-я неделя)

**Цель:** Реализовать RAG-агент (два режима: с RAG / без RAG), 10 контрольных вопросов по базе "Проект Этногенез", сравнение качества ответов.

---

## Что уже реализовано

- **Embedding Server** (:9090) — загрузка файлов → чанкинг (fixed-size + structure) → эмбеддинги (Ollama nomic-embed-text) → FAISS → поиск
- **Chat Server** (:8080) — LLM (DeepSeek/OpenRouter, читает settings.json)
- **База документов:** ~60 книг серии "Проект Этногенез" в FAISS
- **LLM:** та же модель, что выбрана в настройках чата (provider + model из settings.json)

---

## Что СДЕЛАНО

### 1. ✅ `server/rag_agent.py` — ядро RAG

- Читает `server/data/settings.json` (api_keys, provider, model) — **та же LLM, что в чате**
- Метод `ask_no_rag(question)`:
  - прямой запрос к LLM (DeepSeek/OpenRouter)
  - возвращает `{response: string}`
- Метод `ask_with_rag(question)`:
  - эмбеддинг вопроса через `embedder.py` (Ollama)
  - поиск по FAISS: HTTP GET к embed_server :9090 (`/search?q=...&strategy=fixed_size&top_k=5`)
  - **fallback:** если fixed_size не дал результатов → поиск по стратегии `structure`
  - контекст = объединение топ-5 найденных чанков с указанием источника: `[Источник: filename.pdf] / section`
  - prompt = `"Ниже — фрагменты документов... Название файла-источника — часть контекста... Вопрос: {question}"`
  - запрос к той же LLM
  - возвращает `{response: string, sources: [...]}`
- Метод `ask_grade(expected, answer)`:
  - LLM-ассессор: оценивает ответ как `exact / partial / miss`
  - используется для автоматической оценки качества ответов

### 2. ✅ `server/rag_eval.py` — скрипт сравнения (консоль + JSON)

- загружает test_questions.json
- загружает settings.json (провайдер + модель)
- для каждого вопроса: ask_no_rag + ask_with_rag + grade_answer
- выводит таблицу в консоль
- сохраняет отчёт в server/outputs/rag_comparison.json

### 3. ✅ `server/start_rag_eval.bat` — запуск

### 4. ✅ Web UI вкладка "📚 RAG" — ручной ввод вопроса, переключатель режимов, сравнение

### 5. ✅ Web UI вкладка "📊 Оценка" — интерактивная пошаговая проверка

- `GET /rag/questions` — список 10 вопросов
- `POST /rag/ask` — задать вопрос в одном из режимов
- `POST /rag/grade` — оценить ответ (exact/partial/miss)
- Пошаговый прогон: для каждого вопроса → сперва без RAG, потом с RAG → оценка
- Progress bar + таймеры для каждого вопроса
- Итоговая статистика: `📛 Без RAG: ✅=N 🟡=N ❌=N | 📚 С RAG: ✅=N 🟡=N ❌=N`

### 6. ✅ `server/test_questions.json` — 10 вопросов по содержимому книг

Вопросы про сюжет, персонажей, события (а не метаданные):


---

## Финальная архитектура

1. ✅ `rag_agent.py` — агент с двумя режимами + LLM-ассессор
2. ✅ `test_questions.json` — 10 вопросов по **содержимому** книг
3. ✅ `rag_eval.py` — скрипт сравнения (консоль)
4. ✅ `start_rag_eval.bat` — запуск
5. ✅ `chat_server.py` — Web UI:
   - 💬 Чат
   - 📚 RAG (ручной ввод)
   - 📊 Оценка (интерактивная, пошаговая)
   - ⚙️ Настройки
6. ✅ Итоговая таблица с реальным сравнением качества