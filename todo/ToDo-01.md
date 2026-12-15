# ToDo-01: Таймауты проксирования в корневом nginx

Приоритет: P0 (этап A: Стабильность) | Исполнитель: fast-coder | Статус: [ ] не начато

## Проблема

`POST /api/ask` может генерироваться LLM до 300 секунд:

- `backend/routes.py`: `LLM_TIMEOUT = 300` (таймаут backend → Ollama);
- `frontend/src/App.jsx`: `REQUEST_TIMEOUT_MS = 310000` — клиент ждёт 310 с.

Но в корневом `nginx.conf` (оба `location`: `/` и `/api`) не задан
`proxy_read_timeout` — nginx использует дефолт **60 с**. Любая генерация
дольше минуты обрывается nginx'ом: клиент получает 504 (HTML-страницу,
не JSON), фронтенд показывает «Сервис временно недоступен», хотя backend
продолжает работать. Основной сценарий системы нестабилен на медленном
железе.

## Что делаем

В `nginx.conf` в каждый location (или на уровень `server` — на усмотрение
исполнителя, без изменения маршрутов) добавить:

```nginx
proxy_connect_timeout 10s;
proxy_send_timeout    320s;
proxy_read_timeout    320s;
```

Цепочка таймаутов сохраняется: nginx (320 с) > фронтенд (310 с) >
backend LLM (300 с). Маршруты `/` → frontend:3000 и `/api` → backend:8000
не меняются (ADR-004) — меняются только таймауты проксирования.

Конфиг монтируется в контейнер как volume: после правки достаточно
`docker-compose restart nginx` (или полный `docker-compose up -d --build`).

## Файлы

- [MODIFY] `nginx.conf` — директивы таймаутов в существующих location.

## Ограничения

- ADR-004: маршрутизация `/` и `/api` не меняется (по AGENTS.md смена
  маршрутов требует обновления ADR-004 — здесь её нет).
- ADR-010: фронтенд не трогаем, его таймаут 310 с уже согласован.
- `docker-compose.yml`, `backend/*`, `frontend/*` не изменяются.
- Команды Windows PowerShell: `curl.exe` (не `curl`), `docker-compose`.

## Критерии приёмки

- `docker-compose exec nginx nginx -t` — конфиг валиден.
- Директивы применились (проверка внутри контейнера, учитывает volume):
  `docker-compose exec nginx nginx -T | grep proxy_read_timeout` → `320s`.
- `docker-compose up -d --build` (строго `-d`); все четыре сервиса `Up`.
- Регресс по маршрутам: `curl.exe -I http://localhost:8080/` → `200`;
  `curl.exe -s http://localhost:8080/api/health` → JSON `{"status":"ok",...}`.
- `docker-compose logs --tail=50 backend` — без трейсбеков.
