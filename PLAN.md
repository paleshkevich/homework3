## 1. Суть решения
Реализовать backend (FastAPI) в `backend/`, перенеся в него `parser/` и `vector_db/` (контекст сборки `./backend`). Поток данных по ADR-005: Парсер -> Backend -> Ollama (эмбеддинги) -> Backend -> Qdrant. Backend сканирует `/data/md` (read-only), индексирует инкрементально по sha256 файла в payload Qdrant и отдает `/api/search` и `/api/ask`. Папка с документами на хосте задается переменной `MD_HOST_PATH` в `.env` и монтируется в контейнер как `/data/md:ro`. Компромисс: перенос каталогов, смена пути монтирования и появление `.env` меняют зафиксированные решения, поэтому нужны ADR-007, ADR-008 (заменяет ADR-006) и ADR-009.

## 2. Архитектура и затрагиваемые файлы
**Контракты API (префикс `/api`):**
- `GET /api/health` -> `{status, qdrant: bool, ollama: bool}`
- `POST /api/index` -> `{indexed_files, skipped_files, deleted_files, chunks}`
- `POST /api/search` `{query: str, limit: int=5}` -> `[{content, metadata, score}]`
- `POST /api/ask` `{query: str, limit: int=5}` -> `{answer, sources: [{path, header, score}]}`
- Ошибки: 422 валидация, 502 недоступен Ollama/Qdrant, 503 идет индексация, 501 если `llm_model` не задана или не умеет генерировать.

**Payload Qdrant (ADR-002/005):** `content`, `metadata {path, header, chunk_idx, file_hash}`, `embedding`. Вектор 768, Cosine. Point id = uuid5(path#chunk_idx).

**Инкрементальность:** sha256 файла сравнивается с `metadata.file_hash` в Qdrant; совпал - пропуск; изменился - удаление точек по фильтру `metadata.path` и запись новых; файл пропал из `/data/md` - удаление его точек. Полной пересборки коллекции нет.

**Конфигурация (разделение ответственности):**
- `backend/config.yaml` (ADR-005, остается источником параметров подключения и моделей):
```yaml
ollama:
  host: host.docker.internal:11434
  model: nomic-v1.5-f16:latest   # только эмбеддинги, не менять
  llm_model: qwen2.5:3b          # генеративная модель для /api/ask (должна быть скачана: ollama pull qwen2.5:3b)
qdrant:
  host: qdrant:6333
  port: 6333
  collection: docs
docs:
  path: /data/md
```
- `.env` (не коммитится, читается docker-compose) и `.env.example` (коммитится):
```dotenv
MD_HOST_PATH=./data/md        # папка с MD на хосте, любой путь
NGINX_PORT=8080               # внешний порт nginx
BACKEND_PORT=8000
FRONTEND_PORT=3000
QDRANT_PORT=6333
OLLAMA_LLM_MODEL=             # переопределяет ollama.llm_model
```
- Правила: имя модели эмбеддингов только в `config.yaml`; пути контейнера (`/data/md`, `qdrant:6333`, `host.docker.internal:11434`) в `.env` не выносятся; секретов в проекте нет; приоритет для `llm_model`: env `OLLAMA_LLM_MODEL` > `config.yaml`. Загрузчик режет `host:port`, чтобы не дублировать порт.

**Список файлов:**
- `[CREATE] docs/ai/ADR-007-перенос-parser-и-vector_db-в-backend.md`
- `[CREATE] docs/ai/ADR-008-монтирование-data-md-через-переменную-окружения.md` - заменяет ADR-006: внутри контейнера `/data/md:ro`, на хосте любой путь через `MD_HOST_PATH`.
- `[CREATE] docs/ai/ADR-009-env-файлы-и-переменные-окружения.md` - роль `.env`/`.env.example`, список переменных, граница с `config.yaml`.
- `[MODIFY] docs/ai/ADR-006-...md` - статус «Заменено ADR-008».
- `[CREATE] backend/main.py` - приложение FastAPI, lifespan, роутер.
- `[CREATE] backend/routes.py` - health/index/search/ask.
- `[CREATE] backend/models/schemas.py` - pydantic-модели.
- `[CREATE] backend/settings.py` - загрузка `config.yaml` + env-переопределение.
- `[CREATE] backend/requirements.txt` - fastapi, uvicorn, requests, qdrant-client, pyyaml.
- `[CREATE] backend/Dockerfile.backend` - python-slim, uvicorn на 8000.
- `[CREATE] backend/parser/__init__.py`
- `[CREATE] backend/parser/metadata.py` - `extract_metadata(line)` (сейчас отсутствует, chunker его импортирует).
- `[MODIFY] backend/parser/chunker.py` (перенос из `parser/`) - чистая функция, пропуск пустых чанков, fenced-блоки.
- `[MODIFY] backend/vector_db/indexer.py` (перенос из `vector_db/`) - исправления ниже.
- `[DELETE] parser/`, `vector_db/` - перенесены в `backend/`.
- `[MODIFY] backend/config.yaml` - `llm_model`, `collection`, `docs.path: /data/md`.
- `[MODIFY] docker-compose.yml` - том `${MD_HOST_PATH:-./data/md}:/data/md:ro`, порты через переменные, `extra_hosts: host.docker.internal:host-gateway`, `healthcheck` qdrant, `OLLAMA_LLM_MODEL` в `environment` backend.
- `[MODIFY] nginx.conf` - обернуть в `events {}` и `http {}` либо монтировать в `/etc/nginx/conf.d/default.conf`; маршруты `/` и `/api` не менять.
- `[CREATE] .env.example` - см. выше.
- `[MODIFY] .gitignore` - добавить `.env`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.venv/`, `venv/`, `.ruff_cache/` (делает шаг 2).
- `[CREATE] backend/vector_db/__init__.py`.
- `[MODIFY] DECISIONS.md`, `AGENTS.md`, `docs/ai/architecture.md` - структура, путь `/data/md:ro`, правило 6 и правило 7 (`.env` только для compose-переменных по ADR-009), убрать стрелку Парсер -> Qdrant.

**Исправления `indexer.py`:** `/api/embed` принимает `input` и возвращает `embeddings[0]`; URL из `host` без второго порта; `collection_exists` вместо `get_collection`; `query_points` вместо `search`; id и payload по схеме выше.

## 3. Пошаговый план реализации
> Каждый шаг самодостаточен: исполнитель получает от оркестратора только текст своего шага и не читает `PLAN.md`. Поэтому в каждом шаге явно перечислены файлы с пометками `[CREATE]`/`[MODIFY]`/`[MOVE]`/`[DELETE]`, детали и критерии. Оркестратор передаёт шаг целиком.
- **[Шаг 1 | Исполнитель: architect]**: Документация — ✅ ВЫПОЛНЕНО 2026-12-06, ПРОПУСТИТЬ (оркестратору не запускать)
  - **Статус:** DONE
  - **Файл:** `docs/ai/ADR-007..009`, `docs/ai/ADR-006-...md`, `DECISIONS.md`, `AGENTS.md`, `docs/ai/architecture.md`
  - **Детали:** нумерацию ADR сверить с существующими файлами; зафиксировать перенос, монтирование и env.
  - **Критерии выполнения:**
    - Файлы `ADR-007..009` существуют, в `ADR-006` статус «Заменено ADR-008».
    - В `DECISIONS.md` есть записи по ADR-007..009.
    - В `AGENTS.md` и `architecture.md` нет стрелки «Парсер → Qdrant».
  - **Результат:** Созданы `docs/ai/ADR-007-перенос-parser-и-vector_db-в-backend.md`, `docs/ai/ADR-008-монтирование-data-md-через-переменную-окружения.md`, `docs/ai/ADR-009-env-файлы-и-переменные-окружения.md`; ADR-006 помечен «Заменено ADR-008»; обновлены `DECISIONS.md`, `AGENTS.md`, `docs/ai/architecture.md`. Следующий шаг — Шаг 2.
- **[Шаг 2 | Исполнитель: deep-coder]**: Перенос и инфраструктура
  - **Статус:** DONE
  - **Файлы:**
    - `[MOVE]` `parser/` -> `backend/parser/`, `vector_db/` -> `backend/vector_db/` через `git mv` (сейчас в git лежат только `parser/chunker.py` и `vector_db/indexer.py`).
    - `[CREATE]` `backend/requirements.txt` - файла нет, создать.
    - `[CREATE]` `backend/Dockerfile.backend` - файла нет, создать.
    - `[CREATE]` `backend/parser/__init__.py`, `backend/vector_db/__init__.py` - пустые.
    - `[CREATE]` `backend/parser/metadata.py` - заглушка `def extract_metadata(line: str) -> dict: return {}` (нужна, т.к. `chunker.py` делает `from .metadata import extract_metadata`; полную реализацию делает шаг 4).
    - `[CREATE]` `backend/settings.py` - заглушка: `CONFIG_PATH = os.getenv("CONFIG_PATH", "/app/config.yaml")` и `load_config() -> dict` (yaml.safe_load по `CONFIG_PATH`); полную реализацию (`Settings`, `load_settings`) делает шаг 3.
    - `[CREATE]` `backend/main.py` - заглушка: `app = FastAPI()` и `GET /api/health -> {"status": "ok"}` (нужна, чтобы стартовал `uvicorn main:app`; полную реализацию делает шаг 6).
    - `[MODIFY]` `backend/vector_db/indexer.py` - только чтобы модуль импортировался: убрать `open('backend/config.yaml')` на уровне модуля, брать конфиг из `settings.load_config()`; остальную логику не менять (её исправляет шаг 5).
    - `[MODIFY]` `.gitignore` - добавить (если нет): `.env`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.venv/`, `venv/`, `.ruff_cache/`. Не игнорировать `.env.example`. Остальные строки не трогать.
  - **Детали:**
    - Исполнитель НЕ читает `PLAN.md`: всё нужное указано в этом шаге.
    - `requirements.txt`: fastapi, uvicorn, requests, qdrant-client, pyyaml, pytest, httpx; все версии через `==`, подобрать актуальные совместимые и проверить `pip install`.
    - `Dockerfile.backend`: `FROM python:3.12-slim`, `WORKDIR /app`, `COPY requirements.txt .`, `RUN pip install --no-cache-dir -r requirements.txt`, `COPY . .`, `EXPOSE 8000`, `CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]`. Контекст сборки - `backend/`.
    - Импорты в перенесённых файлах - относительно `/app` (`from parser.chunker import ...`, `from settings import ...`).
    - Импорт `vector_db.indexer` не должен обращаться к сети и к файлам вне `/app` на уровне модуля.
  - **Критерии выполнения:**
    - `parser/` и `vector_db/` в корне отсутствуют; `git log --follow backend/parser/chunker.py` и `backend/vector_db/indexer.py` показывают прежние коммиты.
    - Созданы `backend/requirements.txt` (fastapi, uvicorn, requests, qdrant-client, pyyaml с `==`) и `backend/Dockerfile.backend`.
    - `docker build -f backend/Dockerfile.backend backend` проходит без ошибок.
    - `docker run --rm <image> python -c "import parser.chunker, vector_db.indexer"` выполняется из `/app` без ошибок.
    - Контейнер стартует с `CMD uvicorn main:app --host 0.0.0.0 --port 8000`, `GET /api/health` отвечает 200.
    - `git check-ignore .env` подтверждает, что `.env` игнорируется; `.env.example` не игнорируется.
- **[Шаг 3 | Исполнитель: deep-coder]**: Конфиг и env
  - **Статус:** DONE
  - **Файлы:** `[MODIFY]` `backend/settings.py` (поверх заглушки из шага 2), `[MODIFY]` `backend/config.yaml`, `[CREATE]` `.env.example`. `.gitignore` уже обновлён в шаге 2, не менять.
  - **Детали:** `load_settings() -> Settings` (dataclass), `CONFIG_PATH` с дефолтом `/app/config.yaml`; `config.yaml` привести к виду: ollama{host: host.docker.internal:11434, model: nomic-v1.5-f16:latest, llm_model: qwen2.5:3b}, qdrant{host: qdrant:6333, port: 6333, collection: docs}, docs{path: /data/md}; `.env.example`: MD_HOST_PATH=./data/md, NGINX_PORT=8080, BACKEND_PORT=8000, FRONTEND_PORT=3000, QDRANT_PORT=6333, OLLAMA_LLM_MODEL= (пустое); сохранить `load_config()` для совместимости с `indexer`; env `OLLAMA_LLM_MODEL` переопределяет `llm_model`; ошибка при отсутствии обязательных ключей.
  - **Критерии выполнения:**
    - `load_settings()` читает `config.yaml` и возвращает `Settings` с полями ollama, qdrant, docs.
    - Заданный `OLLAMA_LLM_MODEL` переопределяет `llm_model`; пустой или незаданный — берётся значение из yaml (оба случая покрыты тестами).
    - При отсутствии обязательного ключа выбрасывается понятное исключение с именем ключа.
    - `host: qdrant:6333` не даёт URL вида `qdrant:6333:6333`.
    - `CONFIG_PATH` по умолчанию `/app/config.yaml` и переопределяется.
    - `git check-ignore .env` подтверждает игнорирование (правило добавлено в шаге 2); все переменные из `.env.example` перечислены в `docs/ai/ADR-009-env-файлы-и-переменные-окружения.md`.
    - `grep` по `*.py` не находит `nomic` и `qwen`.
- **[Шаг 4 | Исполнитель: deep-coder]**: Парсер
  - **Статус:** TODO
  - **Файлы:** `[MODIFY]` `backend/parser/metadata.py` (поверх заглушки из шага 2), `[MODIFY]` `backend/parser/chunker.py`, `[CREATE]` `backend/tests/__init__.py`, `[CREATE]` `backend/tests/parser/test_chunker.py`, `[MODIFY]` `AGENTS.md` (добавить команду `pytest backend/tests/parser` в раздел команд).
  - **Детали:** `chunk_file(path: str, text: str) -> list[Chunk]`; Chunk = {content, header, chunk_idx}; строки `#` внутри fenced-блоков не заголовки; лимит размера чанка с разбиением по абзацам.
  - **Критерии выполнения:**
    - `chunk_file` — чистая функция: одинаковый вход даёт одинаковый результат.
    - Строка `#` внутри блока ` ``` `` не становится заголовком (тест).
    - Пустые и состоящие из пробелов чанки не возвращаются.
    - Ни один чанк не превышает лимит; длинные секции делятся по абзацам, `chunk_idx` идёт подряд с 0.
    - Файл без заголовков и пустой файл обрабатываются без исключений.
    - `extract_metadata` существует, `import chunker` проходит.
    - Тесты запускаются командой `pytest backend/tests/parser`; команда добавлена в `AGENTS.md`.
- **[Шаг 5 | Исполнитель: deep-coder]**: Индексатор
  - **Статус:** TODO
  - **Файлы:** `[MODIFY]` `backend/vector_db/indexer.py`, `[CREATE]` `backend/tests/vector_db/test_indexer.py`. Исправления: `/api/embed` принимает `input` и возвращает `embeddings[0]`; URL строится из `host` без второго порта; `collection_exists` вместо `get_collection`; `query_points` вместо `search`; id = `uuid5(path#chunk_idx)`; payload `content`, `metadata{path, header, chunk_idx, file_hash}`, `embedding`; инкрементальность по sha256 файла (совпал - пропуск, изменился - удаление точек по фильтру `metadata.path` и запись новых, файл пропал - удаление его точек); имена моделей брать из настроек, не хардкодить.
  - **Детали:** `ensure_collection()`, `embed(texts) -> list[list[float]]`, `index_directory(root) -> IndexReport`, `delete_file(path)`, `search(vector, limit)`; 3 ретрая Ollama, батчи по 32; `/data/md` только на чтение.
  - **Критерии выполнения:**
    - `ensure_collection` создаёт коллекцию 768 / Cosine; повторный вызов ничего не меняет.
    - `embed` шлёт батчи по 32 и делает до 3 ретраев; после трёх неудач выбрасывает ошибку, которую API превращает в 502 (тест с моком Ollama).
    - Point id = `uuid5(path#chunk_idx)`; payload содержит `content`, `metadata{path, header, chunk_idx, file_hash}`, `embedding`.
    - Повторный `index_directory` на неизменных файлах даёт `indexed=0`, `skipped=N`, upsert не вызывается.
    - Изменённый файл: старые точки удалены, новые записаны, точки других файлов не затронуты.
    - Удалённый из каталога файл: его точки удалены.
    - Нет операций записи в `/data/md` (`grep` на `open(..., 'w')`, `write`, `unlink` по пути docs).
    - Используются `collection_exists` и `query_points`.
- **[Шаг 6 | Исполнитель: deep-coder]**: API
  - **Статус:** TODO
  - **Файлы:** `[MODIFY]` `backend/main.py` (заглушка из шага 2), `[CREATE]` `backend/routes.py`, `[CREATE]` `backend/models/__init__.py`, `[CREATE]` `backend/models/schemas.py`, `[CREATE]` `backend/tests/test_api.py`. Контракты (префикс `/api`): `GET /health` -> `{status, qdrant: bool, ollama: bool}`; `POST /index` -> `{indexed_files, skipped_files, deleted_files, chunks}`; `POST /search` `{query, limit=5}` -> `[{content, metadata, score}]`; `POST /ask` `{query, limit=5}` -> `{answer, sources: [{path, header, score}]}`.
  - **Детали:** эндпоинты по контракту; `/api/ask` собирает промпт из top-k чанков и вызывает Ollama `/api/generate` (`stream: false`) с `llm_model`; блокировка параллельного `/api/index`.
  - **Критерии выполнения:**
    - Каждый эндпоинт возвращает схему из контракта (pydantic-модели, `/openapi.json`).
    - 422: пустой `query` или `limit` вне 1..50; 502: Ollama/Qdrant недоступны; 503: идёт индексация; 501: `llm_model` пуст или не умеет генерировать.
    - Ни один из этих сценариев не заканчивается 500 с трейсбеком.
    - `/api/health` возвращает `qdrant` и `ollama` как отдельные bool; при недоступности одного сервиса ответ 200 с `false`.
    - `/api/ask` вызывает `/api/generate` с `stream: false`; `sources` — те же чанки, что были в промпте.
    - Тесты с `TestClient` и моками покрывают все перечисленные коды.
- **[Шаг 7 | Исполнитель: deep-coder]**: Compose и Nginx
  - **Статус:** TODO
  - **Файлы:** `[MODIFY]` `docker-compose.yml`, `[MODIFY]` `nginx.conf`.
  - **Детали:** compose: backend с `build: {context: ./backend, dockerfile: Dockerfile.backend}`; том `${MD_HOST_PATH:-./data/md}:/data/md:ro`; порты через `${NGINX_PORT:-8080}`, `${BACKEND_PORT:-8000}`, `${FRONTEND_PORT:-3000}`, `${QDRANT_PORT:-6333}`; `extra_hosts: ["host.docker.internal:host-gateway"]`; healthcheck qdrant и `depends_on: condition: service_healthy` у backend; `OLLAMA_LLM_MODEL=${OLLAMA_LLM_MODEL:-}` в `environment` backend; контейнера Ollama нет. nginx.conf: обернуть в `events {}` и `http {}` либо монтировать в `/etc/nginx/conf.d/default.conf`; маршруты `/` -> frontend и `/api` -> backend не менять.
  - **Критерии выполнения:**
    - `docker-compose config` проходит; том равен `${MD_HOST_PATH:-./data/md}:/data/md:ro` (проверить с `.env` и без).
    - Контейнера Ollama в compose нет; есть `extra_hosts: host.docker.internal:host-gateway`.
    - Healthcheck qdrant работает, backend стартует после него (`depends_on: condition: service_healthy`).
    - `docker-compose exec nginx nginx -t` успешен.
    - `curl.exe -I http://localhost:8080/` возвращает 200; `curl.exe http://localhost:8080/api/health` возвращает JSON backend.
    - `docker-compose exec backend sh -c "touch /data/md/x"` завершается ошибкой read-only file system.
    - `docker-compose ps` показывает все четыре сервиса running/healthy.

## 4. Критерии приемки и проверки
- `docker-compose config` проходит; при `MD_HOST_PATH` в `.env` том подставляется в `/data/md:ro`.
- `docker-compose up -d --build` поднимает qdrant, backend, frontend, nginx; `docker-compose logs --tail=50 backend` без трейсбеков.
- `docker-compose exec nginx nginx -t` успешен.
- `curl.exe -I http://localhost:8080` возвращает 200; `curl.exe http://localhost:8080/api/health` возвращает `qdrant: true, ollama: true`.
- Первый `POST /api/index` индексирует файлы; повторный возвращает `indexed_files: 0` и ненулевой `skipped_files`.
- После изменения одного файла индексируется только он; остальные точки не меняются.
- `POST /api/search` и `POST /api/ask` возвращают релевантные источники; `/api/ask` не падает с 500 при неверной модели, а возвращает понятную ошибку.
- Запись в `/data/md` из контейнера невозможна; в `.py` нет имен моделей и внешних URL.
- Коллекция: размерность 768, Cosine, payload содержит `content`, `metadata`, `embedding`.
- `.env.example` содержит все используемые переменные.
- Тесты `pytest backend/tests` проходят; команда запуска добавлена в `AGENTS.md`.
- Каждый шаг 2-7 принят только при выполнении всех его пунктов «Критерии выполнения».
- ADR-007, ADR-008, ADR-009 созданы, ADR-006 помечен как заменённый, `DECISIONS.md` и `AGENTS.md` обновлены.
