# todo/ — бэклог и трекер задач docs-qa-system

Создан по итогам архитектурного ревью проекта (2026-12-15). Каждая задача —
самодостаточный файл `ToDo-NN.md`: исполнитель получает только текст своей
задачи и не читает этот индекс и другие задачи.

## Как пользоваться

- Оркестратор выдаёт исполнителю одну задачу целиком (файл `ToDo-NN.md`).
- Статус задачи обновляется в таблице ниже и в шапке её файла:
  `[ ]` не начато / `[~]` в работе / `[x]` выполнено.
- Задачи внутри этапа независимы; порядок между этапами — последовательный.
- Отчёты исполнителей не коммитятся в `todo/` (процессные артефакты удалены
  из git задачей ToDo-04); фиксация — статус в таблице + commit кода.

## Общие ограничения (действуют для всех задач, повторяются выборочно в самих файлах)

1. Никаких облачных сервисов (ADR-001): только локальные ресурсы.
2. Только Qdrant (ADR-002), схема payload: `content`, `metadata`, `embedding`.
3. Ollama только на хосте через `host.docker.internal:11434` (ADR-003).
4. Поток данных через Backend (ADR-005): парсер не пишет в Qdrant напрямую.
5. Инкрементальная индексация, без полной пересборки коллекции.
6. Документы read-only: `${MD_HOST_PATH:-./data/md}:/data/md:ro` (ADR-008).
7. Конфигурация в `backend/config.yaml`; `.env` — только compose-переменные
   и `OLLAMA_LLM_MODEL` (ADR-009).
8. Модель эмбеддингов `nomic-v1.5-f16:latest` — имя из config.yaml, без
   хардкода в `.py`.
9. Frontend только через относительный `/api` (ADR-010), ответ LLM —
   plain text.
10. Не менять маршрутизацию в корневом `nginx.conf` (`/` → frontend,
    `/api` → backend) без обновления ADR-004.
11. Команды Windows PowerShell: `curl.exe` (не `curl`), запуск строго
    `docker-compose up -d --build`, логи без `-f`.

## Таблица задач

| № | Файл | Название | Этап | Приоритет | Исполнитель | Статус | Ключевые файлы |
|---|------|----------|------|-----------|-------------|--------|----------------|
| 01 | ToDo-01.md | Таймауты проксирования в корневом nginx | A: Стабильность | P0 | fast-coder | [ ] | `nginx.conf` |
| 02 | ToDo-02.md | Guard пустого контекста в /api/ask | A: Стабильность | P0 | deep-coder | [ ] | `backend/routes.py`, `backend/tests/test_api.py` |
| 03 | ToDo-03.md | Пагинация scroll в _existing_points | A: Стабильность | P0 | deep-coder | [ ] | `backend/vector_db/indexer.py`, `backend/tests/vector_db/test_indexer.py` |
| 04 | ToDo-04.md | Убрать процессные артефакты из git | B: Гигиена | P1 | fast-coder | [ ] | `PLAN.md`, `PLAN.first.step.md`, `.gitignore` |
| 05 | ToDo-05.md | Дедупликация regex заголовков | B: Гигиена | P1 | fast-coder | [ ] | `backend/parser/chunker.py` |
| 06 | ToDo-06.md | Разделить prod- и dev-зависимости | B: Гигиена | P1 | deep-coder | [ ] | `backend/requirements*.txt`, `backend/Dockerfile.backend` |
| 07 | ToDo-07.md | Почистить .gitignore | B: Гигиена | P1 | fast-coder | [ ] | `.gitignore` |
| 08 | ToDo-08.md | Консистентность документации (ADR, ReadMe) | B: Гигиена | P1 | architect | [ ] | `ReadMe.md`, `docs/ai/ADR-003/004`, `AGENTS.md` |
| 09 | ToDo-09.md | Кэширование настроек (load_settings) | C: Улучшения | P2 | deep-coder | [ ] | `backend/settings.py`, `backend/tests/test_settings.py` |
| 10 | ToDo-10.md | Пробросы портов только на loopback | C: Улучшения | P2 | deep-coder | [ ] | `docker-compose.yml`, `docs/ai/ADR-003` |
| 11 | ToDo-11.md | Restart-политики сервисов | C: Улучшения | P2 | fast-coder | [ ] | `docker-compose.yml` |
| 12 | ToDo-12.md | Однопроходная индексация [бэклог] | C: Улучшения | P2 | deep-coder | [ ] | `backend/vector_db/indexer.py` |

## Конфликты по файлам

- `docker-compose.yml` — затрагивают ToDo-10 и ToDo-11: выполнять строго
  последовательно, вторая задача мержится поверх первой.
- `backend/Dockerfile.backend` + `requirements.txt` — ToDo-06.
- `nginx.conf` — только ToDo-01.
- Остальные задачи пересечений по файлам не имеют.

## Рекомендуемый порядок

1. **Этап A (P0):** ToDo-01 → ToDo-02 → ToDo-03 — закрывают нестабильность
   главного сценария `/api/ask` и надёжность индексации.
2. **Этап B (P1):** ToDo-04 → ToDo-08 — репозиторий и документация;
   порядок внутри этапа любой.
3. **Этап C (P2):** ToDo-09, ToDo-10 → ToDo-11; ToDo-12 — бэклог, брать
   по желанию.
