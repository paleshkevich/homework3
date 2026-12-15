# ToDo-06: Разделить prod- и dev-зависимости

Приоритет: P1 (этап B: Гигиена) | Исполнитель: deep-coder | Статус: [ ] не начато

## Проблема

`backend/requirements.txt` содержит семь зависимостей, из которых
`pytest==8.3.4` и `httpx==0.28.1` — тестовые (httpx нужен
`fastapi.testclient`). Dockerfile ставит всё одной командой
`pip install --no-cache-dir -r requirements.txt`, то есть **прод-образ
backend тащит тестовый фреймворк** — лишний вес образа и поверхностная
площадь зависимостей без пользы для рантайма.

## Что делаем

1. `requirements.txt` — только рантайм-зависимости:

```
fastapi==0.115.6
uvicorn==0.34.0
requests==2.32.3
qdrant-client==1.12.1
pyyaml==6.0.2
```

2. [CREATE] `backend/requirements-dev.txt` — включает prod плюс тесты
   (позволяет ставить dev-окружение одной командой):

```
-r requirements.txt
pytest==8.3.4
httpx==0.28.1
```

3. [MODIFY] `backend/Dockerfile.backend` — без изменений логики, но
   убедиться, что ставится только `requirements.txt` (не `-r
   requirements-dev.txt`). Файл менять не требуется, если команда уже
   `RUN pip install --no-cache-dir -r requirements.txt` — тогда правка
   ограничивается п.1–2. Указание для запуска тестов на хосте:
   `pip install -r backend/requirements-dev.txt`.

4. [MODIFY] `AGENTS.md` — в раздел команд добавить установку
   dev-зависимостей для запуска тестов на хосте.

## Файлы

- [MODIFY] `backend/requirements.txt` — удалить pytest, httpx.
- [CREATE] `backend/requirements-dev.txt` — `-r requirements.txt` +
  pytest, httpx.
- [MODIFY] `AGENTS.md` — команда установки dev-зависимостей.

## Ограничения

- Версии не меняем и не ослабляем (никаких `>=`): точные `==` остаются
  как в PLAN-е (политика проекта).
- Контекст сборки — `./backend` (ADR-007), Dockerfile менять не
  требуется: он уже ставит только `requirements.txt`.
- `docker-compose.yml` не трогаем.
- Тесты на хосте: `python -m pytest backend/tests -v` после установки
  `requirements-dev.txt` — httpx уже используется
  `fastapi.testclient` в `test_api.py`.

## Критерии приёмки

- `grep -i "pytest\|httpx" backend/requirements.txt` → пусто.
- `docker-compose build backend` проходит; `docker-compose up -d
  --build` поднимает backend.
- `docker-compose exec backend pip list | grep -i pytest` → пусто
  (pytest не в образе).
- `pip install -r backend/requirements-dev.txt` на хосте + `python -m
  pytest backend/tests -v` — все тесты зелёные.
- В `AGENTS.md` документирована установка dev-зависимостей.
