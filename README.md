# Document Term & Abbreviation Extractor

Система автоматического извлечения **терминов и определений** и **сокращений** из отсканированных PDF-документов (ГОСТ, ОСТ и пр.) с сохранением результатов в PostgreSQL.

---

## Архитектура

```
input/              ← кладём сюда PDF-файлы
   ├── ГОСТ 1.1-2002.pdf
   └── ...

[processor]  ─── EasyOCR (GPU) ──→  text
                 DocumentExtractor   ──→  abbrevs + terms
                       ↓
              [PostgreSQL]  ←──  [api]  ←──  HTTP-клиент
```

### Сервисы (`docker-compose.yml`)

| Сервис      | Описание                                          | Порт  |
|-------------|---------------------------------------------------|-------|
| `db`        | PostgreSQL 16                                      | 5432  |
| `processor` | OCR + извлечение + запись в БД (цикл каждые 60 с) | —     |
| `api`       | FastAPI REST — запросы по имени документа          | 8000  |

---

## Быстрый старт

```bash
# 1. Склонируйте / распакуйте проект
cd <project-dir>

# 2. Скопируйте конфиг
cp .env.example .env

# 3. Положите PDF в папку input/
cp /path/to/your/docs/*.pdf input/

# 4. Запустите
docker compose up --build
```

Логи процессора покажут прогресс. Когда статус документа станет `done`, результаты доступны через API.

---

## REST API

Документация (Swagger UI): **http://localhost:8000/docs**

### Основные эндпоинты

```
GET  /documents                       — список всех документов и их статусов
GET  /documents/{filename}            — полный результат (термины + сокращения)
GET  /documents/{filename}/terms      — только термины и определения
GET  /documents/{filename}/abbreviations — только сокращения
GET  /health                          — health-check
```

### Примеры

```bash
# Список документов
curl http://localhost:8000/documents

# Все данные по конкретному файлу
curl "http://localhost:8000/documents/ГОСТ%201.1-2002.pdf"

# Только сокращения
curl "http://localhost:8000/documents/ГОСТ%201.1-2002.pdf/abbreviations"

# Только термины
curl "http://localhost:8000/documents/ГОСТ%201.1-2002.pdf/terms"
```

---

## Схема БД

```sql
documents        -- метаданные файла + статус обработки
  id, filename, status, processed_at, error_message

abbreviations    -- сокращения (FK → documents)
  id, document_id, abbreviation, definition

terms            -- термины и определения (FK → documents)
  id, document_id, term, definition
```

Запрос напрямую в PostgreSQL:

```sql
SELECT a.abbreviation, a.definition
FROM abbreviations a
JOIN documents d ON d.id = a.document_id
WHERE d.filename = 'ГОСТ 1.1-2002.pdf';
```

---

## Отказоустойчивость

| Сценарий | Поведение |
|----------|-----------|
| Перезапуск сервиса | Документы со статусом `done` пропускаются; `processing` → сброс в `pending` и повтор |
| Ошибка OCR/парсинга | Статус `error`, сообщение сохраняется; документ будет перепробован на следующем цикле |
| Новые файлы в `input/` | Обнаруживаются автоматически на каждом цикле сканирования |

---

## Конфигурация (`.env`)

| Переменная         | По умолчанию                                | Описание                                 |
|--------------------|---------------------------------------------|------------------------------------------|
| `DATABASE_URL`     | `postgresql://docuser:docpass@db:5432/docdb`| Строка подключения к PostgreSQL          |
| `INPUT_DIR`        | `/app/input`                                | Папка с входными PDF                     |
| `USE_GPU`          | `true`                                      | GPU для EasyOCR (false = CPU fallback)   |
| `OCR_LANGUAGES`    | `["ru", "en"]`                              | Языки OCR                                |
| `SCAN_INTERVAL_SEC`| `60`                                        | Интервал проверки новых файлов (секунды) |
| `OCR_DPI`          | `300`                                       | Разрешение при конвертации PDF → картинка |

---

## Технический стек

- **OCR**: [EasyOCR](https://github.com/JaidedAI/EasyOCR) — поддержка русского языка, GPU-ускорение (CUDA 11.8), автоматический fallback на CPU
- **Предобработка**: OpenCV (grayscale → Gaussian denoise → Otsu binarisation → deskew)
- **PDF → изображения**: pdf2image (Poppler)
- **Извлечение**: regex + эвристики, адаптированные под структуру ГОСТ/ОСТ
- **БД**: PostgreSQL + SQLAlchemy 2.x
- **API**: FastAPI + Uvicorn
- **Контейнеризация**: Docker + docker-compose (NVIDIA runtime для GPU)

---

## Ограничения по VRAM

EasyOCR с моделями `ru`+`en` потребляет ~1–3 ГБ VRAM. При `OCR_DPI=300` и страницах A4 — пиковая нагрузка ~4–5 ГБ. Лимит 32 ГБ позволяет обрабатывать несколько документов параллельно или использовать более крупные модели.
