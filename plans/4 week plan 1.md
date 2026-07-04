# План: Сервер эмбеддингов с Web UI + 2 стратегии chunking

**Цель:** Создать локальный сервер для индексации документов, который разбивает тексты на чанки двумя способами, генерирует эмбеддинги через Ollama (nomic-embed-text), сохраняет в FAISS + JSON, и позволяет искать по индексу.

**Стек:**
- **Ollama** + **nomic-embed-text** — эмбеддинги (768-мерные вектора)
- **Python 3.14** — сервер на aiohttp
- **FAISS** — поиск по векторам
- **pymupdf** — чтение PDF
- **JSON** — хранение метаданных

---

## Архитектура

```
server/
├── rag/
│   ├── data/
│   │   └── profiles/
│   │       ├── default/       ← 512/50, обе стратегии
│   │       │   ├── fixed.index
│   │       │   ├── fixed_meta.json
│   │       │   ├── struct.index
│   │       │   ├── struct_meta.json
│   │       │   └── files_index.json
│   │       └── books-256/     ← 256/30, другой профиль
│   │           └── ...
│   └── uploads/               ← файлы общие
│
├── embed_server.py     ← HTTP сервер + Web UI
├── chunker.py          ← FixedSizeChunker + StructureChunker
├── embedder.py         ← Клиент ollama
├── index_store.py      ← FAISS + JSON хранилище (с поддержкой профилей)
│
├── start_rag.bat       ← Запуск RAG
└── start_all.bat       ← Запуск всех серверов
```

---

## Файлы проекта

```
server/
├── rag/
│   ├── data/
│   │   └── profiles/
│   │       └── default/
│   │           ├── fixed.index
│   │           ├── fixed_meta.json
│   │           ├── struct.index
│   │           ├── struct_meta.json
│   │           └── files_index.json
│   └── uploads/
│
├── embed_server.py     ← HTTP сервер + Web UI
├── chunker.py          ← Chunker'ы
├── embedder.py         ← Ollama клиент
├── index_store.py      ← IndexStore с профилями
├── start_rag.bat
└── start_all.bat
```

---

## Как работает

### Загрузка файла
1. Multipart/form-data: `file` + `profile` (имя) + `chunk_size` + `overlap` + `use_fixed` + `use_struct`
2. Файл сохраняется в `rag/uploads/`
3. Fixed-size + Structure чанкеры с указанными параметрами
4. Эмбеддинги → FAISS
5. В метаданных чанка сохраняются `chunk_size`, `overlap`, `strategy`
6. Всё сохраняется в `rag/data/profiles/<profile_name>/`

### Профили
- Каждый профиль = отдельная папка с FAISS + JSON
- Default: создаётся при старте, 512/50, обе стратегии
- Переключение: `POST /profile/switch?name=...` — загружает другой FAISS
- Список: `GET /profiles` — сканирует `rag/data/profiles/`
- Удаление: `POST /profile/delete?name=...` — удаляет папку профиля

### API

| Method | Path | Описание |
|--------|------|----------|
| GET | `/` | Web UI |
| POST | `/upload` | Загрузить файл |
| GET | `/search?q=...&strategy=...` | Поиск |
| GET | `/stats` | Статистика |
| GET | `/files` | Список файлов |
| GET | `/compare` | Сравнение профилей/стратегий |
| GET | `/profiles` | Список профилей |
| POST | `/profile/switch?name=...` | Переключить профиль |
| POST | `/profile/delete?name=...` | Удалить профиль |

### Web UI

**Upload:**
- Название профиля (text, default="default")
- chunk_size (number, default=512)
- overlap (number, default=50)
- ✅ Fixed-size (чекбокс, вкл)
- ✅ Structure (чекбокс, вкл)
- 📁 Файл / 📁 Папка

**Profile (новая вкладка):**
- Выпадающий список активного профиля
- Кнопка "Удалить" (с подтверждением)
- Статистика профиля

**Compare:**
- Таблица: строки = профили, колонки = параметры (chunk_size, overlap, всего чанков fixed/structure)

---

## Chunker'ы

### FixedSizeChunker
- `chunk_size` — число слов в чанке (по умолч. 512)
- `overlap` — пересечение между чанками (по умолч. 50)

### StructureChunker
- `.md` — по заголовкам `##`/`###`
- `.pdf` — по страницам
- `.txt` — по пустым строкам

Метаданные:
```json
{
  "chunk_id": 1,
  "text": "...",
  "strategy": "fixed_size",
  "chunk_size": 256,
  "overlap": 30,
  "source": "file.pdf",
  "section": "Глава 1",
  "token_count": 256
}
```

---

## Запуск

```bash
cd server && py embed_server.py
# или
server/start_rag.bat
```

После запуска: `http://localhost:9090`