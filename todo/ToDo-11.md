# ToDo-11: Restart-политики сервисов

Приоритет: P2 (этап C: Улучшения) | Исполнитель: fast-coder | Статус: [ ] не начато

## Проблема

Ни один сервис в `docker-compose.yml` не имеет `restart`-политики.
Docker daemon при рестарте хоста (или случайной смерти контейнера —
например, Qdrant по OOM) не поднимет систему обратно: пользователь
зайдёт на `http://localhost:8080` и получит отказ соединения без
понятной причины. Для локальной «всегда готовой» системы это
неожиданное поведение.

## Что делаем

Добавить в `docker-compose.yml` каждому из четырёх сервисов:

```yaml
    restart: unless-stopped
```

Выбор `unless-stopped` (а не `always`): если пользователь осознанно
остановил систему (`docker-compose stop`/`down`), она не должна
самовольно подниматься при перезапуске Docker Desktop.

Согласование с остальной конфигурацией:
- `depends_on: condition: service_healthy` у backend сохраняется;
  при рестарте qdrant healthcheck отработает и backend подождёт;
- `depends_on` у frontend/nginx — простые (без healthcheck), при
  рестарте порядок некритичен: nginx вернёт 502 на первые секунды
  (уже существующее поведение, не ухудшааем).

## Файлы

- [MODIFY] `docker-compose.yml` — по одной строке `restart:
  unless-stopped` на сервис (qdrant, backend, frontend, nginx).

## Ограничения

- Контейнера Ollama в compose не появилось (ADR-003, запрет).
- Том `qdrant_data` и read-only-монтирование не затрагиваются.
- `docker-compose stop` обязан останавливать систему насовсем —
  это критерий выбора `unless-stopped`.
- Задача конфликтует по файлу с ToDo-10 — рекомендуемый порядок:
  сначала ToDo-11, потом ToDo-10.

## Критерии приёмки

- `docker-compose config` проходит; в выводе у каждого сервиса
  `restart: unless-stopped`.
- `docker-compose up -d --build`; все четыре сервиса `Up`.
- `docker-compose restart docker` невозможен — вместо него проверка
  `docker-compose stop` → `docker-compose ps` показывает Exit/затем
  `docker-compose start` поднимает всё обратно.
- `curl.exe -I http://localhost:8080` → 200 после подъёма.
- Логи `docker-compose logs --tail=50 backend` без трейсбеков.
