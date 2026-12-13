## 1. Суть решения
Реализовать frontend на **Vite + React** (JavaScript, без TypeScript): форма с полем вопроса, кнопкой отправки, зоной ответа и списком источников. Запросы идут на **относительный** `/api/ask` (same-origin через nginx, CORS не нужен). В dev-режиме (`npm run dev`) `/api` проксируется Vite на `http://localhost:8000`. Образ frontend — multistage: `node:20-alpine` (сборка) → `nginx:alpine` (раздача статики на порту 3000, SPA-фолбэк). Тестов фронтенда нет, проверка ручная (фиксируется в ADR-010). Решения оформляются в ADR-010.

Компромиссы:
- Внутренний `frontend/nginx.conf` — это только статический сервер контейнера frontend; корневой `nginx.conf` (`/` → frontend:3000, `/api` → backend:8000) не меняется (ADR-004).
- Без CORS-middleware в backend, без правок backend вообще.
- Ответ LLM рендерится как plain text (без markdown и `dangerouslySetInnerHTML`) — защита от XSS.

---

## 2. Архитектура и затрагиваемые файлы

**Контракт backend (не менять):** `POST /api/ask`
- Запрос: `{query: string (непустой, не из одних пробелов), limit?: int 1..50, по умолчанию 5}`.
- Ответ 200: `{answer: string, sources: [{path: string, header: string, score: number}]}`.
- Ошибки: `422` (`detail` — **массив** объектов валидации `[{msg, loc, ...}]`), `501` (`detail` — строка, `llm_model` не задана), `502` (`detail` — строка, Ollama/Qdrant недоступны), `500` (`{"detail": "Internal server error"}`). Если backend недоступен, nginx вернёт `502`/`504` с **HTML**-телом, не JSON.
- Таймаут генерации на backend — 300 с.

**Поток:** Браузер → nginx (`:8080`, `NGINX_PORT`) → `/` на `frontend:3000` (nginx:alpine со статикой), `/api` на `backend:8000`.

**Состояния UI:** `idle` / `loading` / `success` / `error`. Во время `loading` кнопка и поле заблокированы; повторная отправка невозможна.

**Список файлов:**
- `[CREATE] docs/ai/ADR-010-frontend-стек-и-раздача-статики.md` — Vite+React, multistage → nginx:alpine, относительный `/api`, dev-proxy, отсутствие тестов фронтенда (ручная проверка), plain-text рендер ответа.
- `[MODIFY] DECISIONS.md` — запись про ADR-010.
- `[MODIFY] docs/ai/architecture.md` — структура `frontend/` и путь `frontend/Dockerfile.frontend` (сейчас ошибочно в корне).
- `[MODIFY] AGENTS.md` — команды frontend (`npm install`, `npm run dev` на 5173, `npm run build`), порт, правило про относительный `/api`.
- `[MODIFY] ReadMe.md` — раздел «Тестирование фронтенда» и порты.
- `[CREATE] frontend/package.json` — `react`, `react-dom`, dev: `vite`, `@vitejs/plugin-react`; scripts `dev`, `build`, `preview`; версии точные, без `^` и `~`.
- `[CREATE] frontend/package-lock.json` — генерируется `npm install`, коммитится.
- `[CREATE] frontend/vite.config.js` — plugin react; `server: {host: true, port: 5173, proxy: {'/api': 'http://localhost:8000'}}`.
- `[CREATE] frontend/index.html` — корень frontend (не `src/`): `<div id="root">`, `<script type="module" src="/src/main.jsx">`, `lang="ru"`, `<title>Q&A System</title>`.
- `[CREATE] frontend/src/main.jsx` — точка входа: `createRoot(document.getElementById('root')).render(<App />)`; стили подключаются в `App.jsx` (`./App.css`).
- `[MOVE] frontend/src/App.js` → `frontend/src/App.jsx` через `git mv`, затем `[MODIFY]` — интерфейс и логика.
- `[CREATE] frontend/src/App.css` — стили (сейчас `App.js` импортирует несуществующий файл).
- `[CREATE] frontend/src/api.js` — `askQuestion(query, {signal})`.
- `[CREATE] frontend/nginx.conf` — внутренний сервер статики: `listen 3000`, `root /usr/share/nginx/html`, `try_files $uri /index.html`.
- `[CREATE] frontend/Dockerfile.frontend` — multistage (см. шаг 5).
- `[CREATE] frontend/.dockerignore` — `node_modules`, `dist`, `.env`, `*.log`.
- `[MODIFY] .gitignore` — убедиться, что `node_modules` уже игнорируется (есть), добавить `dist/` и `frontend/dist/`, если отсутствуют. `package-lock.json` НЕ игнорировать.
- Не менять: `nginx.conf` (корень), `docker-compose.yml` (сервис `frontend` уже собирает `./frontend` + `Dockerfile.frontend`, порт `${FRONTEND_PORT:-3000}:3000`), `backend/*`.

---

## 3. Пошаговый план реализации
> Каждый шаг самодостаточен: исполнитель получает от оркестратора только текст своего шага и не читает `PLAN.md`. Поэтому контракт API и ограничения повторены в шагах.

- **[Шаг 1 | Исполнитель: architect]**: Документация и ADR-010
  - **Статус:** DONE
  - **Файлы:** `[CREATE]` `docs/ai/ADR-010-frontend-стек-и-раздача-статики.md`, `[MODIFY]` `DECISIONS.md`, `[MODIFY]` `docs/ai/architecture.md`, `[MODIFY]` `AGENTS.md`, `[MODIFY]` `ReadMe.md`.
  - **Детали:**
    - Формат ADR — как у существующих (`### ADR-010: ...`, **Статус:** Принято, Контекст, Решение, Альтернативы и компромиссы). Статус «Принято».
    - Решение в ADR-010: (1) Vite + React на JS; (2) относительные запросы `/api/*`, same-origin через nginx, CORS в backend не добавляется; dev-proxy Vite `/api` → `http://localhost:8000`; (3) образ frontend — multistage `node:20-alpine` → `nginx:alpine`, статика на порту 3000, `try_files $uri /index.html`; (4) корневой `nginx.conf` и маршруты ADR-004 не меняются; (5) автотестов фронтенда нет, проверка ручная (по критериям приёмки); (6) ответ LLM рендерится как plain text, без `dangerouslySetInnerHTML`; (7) `package-lock.json` коммитится, версии зависимостей точные. Альтернативы: CRA (устарел), dev-сервер в compose (нет SPA-фолбэка, dev-режим в проде), Vitest+RTL (отклонено осознанно).
    - `DECISIONS.md`: запись ADR-010 в раздел «Архитектурные решения» в том же стиле; в «Продуктовых решениях» уточнить «Веб-интерфейс на React (Vite)».
    - `docs/ai/architecture.md`: убрать `Dockerfile.frontend` из корня; в `frontend/` показать `Dockerfile.frontend`, `nginx.conf`, `vite.config.js`, `index.html`, `package.json`, `src/` (`main.jsx`, `App.jsx`, `App.css`, `api.js`); добавить ADR-010 в список ADR.
    - `AGENTS.md`: в «Технологический стек» уточнить Vite; в «Команды» — `cd frontend && npm install && npm run dev` (порт 5173, `/api` проксируется на `localhost:8000`), `npm run build`; пометка «тестов фронтенда нет (ADR-010)»; в «Жёсткие ограничения» — frontend обращается к backend только по относительному `/api` (без хардкода хоста/порта, без прямого доступа к Qdrant/Ollama); ADR-001 — ADR-010 в Definition of Done.
    - `ReadMe.md`: раздел 4 — dev: `npm run dev` → http://localhost:5173 (нужен запущенный backend на `:8000`); через Docker — http://localhost:8080 (nginx) и http://localhost:3000 (прямо frontend); раздел «Соблюдение ADR» дополнить ADR-010.
    - Исполнитель НЕ читает `PLAN.md`.
  - **Критерии выполнения:**
    - Файл `docs/ai/ADR-010-...md` существует, статус «Принято», содержит все 7 пунктов решения.
    - `DECISIONS.md` содержит запись ADR-010 со ссылкой на файл.
    - В `architecture.md` `Dockerfile.frontend` находится в `frontend/`, корневой `Dockerfile.frontend` отсутствует в схеме.
    - В `AGENTS.md` и `ReadMe.md` команды и порты совпадают с ADR-010 (5173 dev, 3000 контейнер, 8080 nginx).
    - Корневой `nginx.conf` и ADR-004 не изменены.

- **[Шаг 2 | Исполнитель: deep-coder]**: Каркас frontend (Vite + React)
  - **Статус:** TODO
  - **Файлы:** `[CREATE]` `frontend/package.json`, `[CREATE]` `frontend/package-lock.json`, `[CREATE]` `frontend/vite.config.js`, `[CREATE]` `frontend/index.html`, `[CREATE]` `frontend/src/main.jsx`, `[MOVE]` `frontend/src/App.js` → `frontend/src/App.jsx` (`git mv`), `[CREATE]` `frontend/src/App.css`, `[MODIFY]` `.gitignore`.
  - **Детали:**
    - `package.json`: `"private": true`, `"type": "module"`, scripts `dev: vite`, `build: vite build`, `preview: vite preview`; зависимости `react`, `react-dom` (актуальные стабильные, точные версии без `^`/`~`), devDependencies `vite`, `@vitejs/plugin-react`. Выполнить `npm install` в `frontend/`, закоммитить `package-lock.json`.
    - `vite.config.js`: `server: { host: true, port: 5173, proxy: { '/api': 'http://localhost:8000' } }`.
    - `index.html` — в корне `frontend/`, не в `src/`; `<div id="root"></div>`; `<script type="module" src="/src/main.jsx"></script>`.
    - `App.jsx` пока остаётся заглушкой с заголовком «Q&A System» (импорт `./App.css` теперь валиден, файл создан, можно пустой/с базовым стилем). Старый `App.js` не оставлять.
    - `.gitignore`: добавить `dist/` (если нет); `node_modules` уже игнорируется; `package-lock.json` не игнорировать.
    - Исполнитель НЕ читает `PLAN.md`.
  - **Критерии выполнения:**
    - `cd frontend && npm install && npm run build` завершается без ошибок, создаётся `frontend/dist/index.html`.
    - `npm run dev` поднимает http://localhost:5173 и показывает «Q&A System».
    - `frontend/src/App.js` отсутствует; `git log --follow frontend/src/App.jsx` показывает историю `App.js`.
    - `git check-ignore frontend/node_modules frontend/dist` подтверждает игнор; `package-lock.json` в git.
    - В `package.json` нет версий с `^`/`~`.

- **[Шаг 3 | Исполнитель: fast-coder]**: HTTP-клиент `api.js`
  - **Статус:** TODO
  - **Файл:** `[CREATE]` `frontend/src/api.js`
  - **Детали:**
    - Экспорт `askQuestion(query, { signal } = {})`: `fetch('/api/ask', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({ query }), signal })`. URL строго относительный, без `localhost`, хоста и порта. `limit` не передавать (дефолт backend = 5).
    - Контракт успеха: `{answer: string, sources: [{path, header, score}]}`; вернуть объект как есть.
    - Обработка ошибок: бросать `Error` с понятным русским сообщением. Если `!res.ok`: попытаться разобрать тело только при `content-type` с `application/json`; `detail` строка → использовать её; `detail` массив (422) → объединить `msg` через `; `; иначе (HTML от nginx, пустое тело) → `Сервер вернул ошибку ${res.status}`. Статусы: 501 → «Модель генерации не настроена» (+detail), 502/504 → «Сервис временно недоступен» (+detail, если есть), 500 → «Внутренняя ошибка сервера».
    - Сетевая ошибка (`TypeError`) → «Нет соединения с сервером». `AbortError` пробросить без изменений (его обработает вызывающий код).
    - Таймаут не в `api.js`: управляет вызывающий через `signal`.
    - Исполнитель НЕ читает `PLAN.md`.
  - **Критерии выполнения:**
    - `grep -n "localhost\|http://\|:8080\|:8000" frontend/src/api.js` ничего не находит.
    - При 422 с массивом `detail` сообщение — склеенные `msg`, не `[object Object]`.
    - При HTML-теле ответа (502 от nginx) не возникает `Unexpected token '<'`.
    - `AbortError` не превращается в обычное сообщение об ошибке.

- **[Шаг 4 | Исполнитель: fast-coder]**: Интерфейс `App.jsx` и стили
  - **Статус:** TODO
  - **Файлы:** `[MODIFY]` `frontend/src/App.jsx`, `[MODIFY]` `frontend/src/App.css`
  - **Детали:**
    - Использует `askQuestion` из `./api.js`. Хуки: `useState` для `query`, `status` (`idle|loading|success|error`), `result` (`{answer, sources}`), `error`; `useRef` для `AbortController`; `useEffect` с cleanup — отмена запроса при размонтировании.
    - Разметка: `<form onSubmit>` с `<textarea>` (placeholder на русском, `aria-label`), кнопка «Спросить» (`type="submit"`). Enter отправляет форму, Shift+Enter — перенос строки (обработка `onKeyDown`).
    - Валидация: `query.trim()` пусто → запрос не отправляется, кнопка `disabled`. Отправлять `query.trim()`.
    - При отправке: прерывать предыдущий запрос, создавать новый `AbortController`, `setTimeout(() => controller.abort(), 310000)` (очищать в `finally`); статус `loading` — поле и кнопка `disabled`, видимый индикатор «Ищу ответ…». Игнорировать результат устаревшего запроса.
    - Успех: показать ответ в блоке с `white-space: pre-wrap; overflow-wrap: anywhere` как **plain text** (без `dangerouslySetInnerHTML`, без markdown). Под ответом — список «Источники»: `path` — `header` (score с 2 знаками), пропускать пустой список. Ключи элементов — стабильные (`path|header|index`).
    - Ошибка: блок с `role="alert"` и текстом из `Error.message`; `AbortError` по таймауту → «Превышено время ожидания ответа»; отмена при размонтировании — молча.
    - `App.css`: базовая вёрстка (центрированный контейнер, max-width ~800px, читаемые отступы и шрифт), стили для `disabled`, ошибки (красный акцент), ответа и источников. Без внешних шрифтов/CDN (офлайн, ADR-001).
    - Исполнитель НЕ читает `PLAN.md`.
  - **Критерии выполнения:**
    - Рендерятся: поле ввода, кнопка, пустая зона ответа.
    - Пустой или пробельный ввод: запрос не уходит, кнопка неактивна.
    - Во время запроса поле и кнопка заблокированы; повторная отправка невозможна.
    - Успешный ответ и список источников видны под полем; HTML в тексте ответа выводится как текст, не интерпретируется.
    - Ошибки 422/501/502/500/сетевая отображаются в `role="alert"`; после ошибки форма снова доступна.
    - `grep -rn "dangerouslySetInnerHTML" frontend/src` ничего не находит; в `frontend/src` нет внешних URL (`http://`, `https://`).
    - `npm run build` проходит без ошибок и предупреждений о неразрешённых импортах.

- **[Шаг 5 | Исполнитель: deep-coder]**: Docker-образ frontend
  - **Статус:** TODO
  - **Файлы:** `[CREATE]` `frontend/Dockerfile.frontend`, `[CREATE]` `frontend/nginx.conf`, `[CREATE]` `frontend/.dockerignore`
  - **Детали:**
    - `Dockerfile.frontend` (контекст сборки — `frontend/`): стадия `build`: `FROM node:20-alpine AS build`, `WORKDIR /app`, `COPY package.json package-lock.json ./`, `RUN npm ci`, `COPY . .`, `RUN npm run build`. Финальная стадия: `FROM nginx:alpine`, `COPY nginx.conf /etc/nginx/conf.d/default.conf`, `COPY --from=build /app/dist /usr/share/nginx/html`, `EXPOSE 3000`.
    - `frontend/nginx.conf` — содержимое `server`-блока для `conf.d/default.conf`: `listen 3000; server_name _; root /usr/share/nginx/html; index index.html; location / { try_files $uri $uri/ /index.html; }`. Блока `/api` здесь нет (проксирует корневой nginx).
    - `.dockerignore`: `node_modules`, `dist`, `.env`, `*.log`, `.git`.
    - `docker-compose.yml` НЕ менять (уже: build `./frontend` + `Dockerfile.frontend`, порт `${FRONTEND_PORT:-3000}:3000`). Корневой `nginx.conf` НЕ менять.
    - Исполнитель НЕ читает `PLAN.md`.
  - **Критерии выполнения:**
    - `docker-compose config` проходит; контекст frontend — `./frontend`, `dockerfile: Dockerfile.frontend`.
    - `docker-compose build frontend` проходит; образ не содержит `node_modules` и исходников (только статика + nginx).
    - `docker-compose up -d --build` поднимает все четыре сервиса; `docker-compose ps` — frontend `Up`.
    - `curl.exe -I http://localhost:3000` возвращает 200 и `Content-Type: text/html`.
    - `curl.exe -I http://localhost:3000/некий/путь` возвращает 200 (SPA-фолбэк на `index.html`).
    - `docker-compose exec nginx nginx -t` успешен.

- **[Шаг 6 | Исполнитель: deep-coder]**: Сквозная ручная проверка
  - **Статус:** TODO
  - **Файлы:** без изменений кода; только проверка (исправления — минимальные и только во frontend-файлах из шагов 2–5).
  - **Детали:**
    - Предусловия: Ollama запущена на хосте, скачаны модели (`nomic-v1.5-f16:latest` и `llm_model` из `backend/config.yaml`), в `.env` (если используется) `MD_HOST_PATH` указывает на **небольшую** папку с `.md` (в `data/` ≈5400 файлов — полная индексация очень долгая), выполнен `POST /api/index` (`curl.exe -X POST http://localhost:8080/api/index`), `GET /api/health` → `qdrant: true, ollama: true`.
    - Проверить через nginx `http://localhost:8080`: отправка вопроса, отображение ответа и источников; пустой ввод; Enter/Shift+Enter; блокировка на время запроса.
    - Проверить ошибки: остановить backend (`docker-compose stop backend`) → понятное сообщение (HTML 502 не ломает UI); пустой `llm_model` → сообщение про настройку модели (501); вернуть backend обратно.
    - Проверить, что в DevTools → Network запрос идёт на `http://localhost:8080/api/ask` (относительный путь), без CORS-ошибок и preflight.
    - Проверить dev-режим: `cd frontend && npm run dev`, http://localhost:5173, запрос проходит через proxy на `localhost:8000`.
    - `docker-compose logs --tail=50 backend` — без трейсбеков.
  - **Критерии выполнения:**
    - Все пункты раздела 4 выполнены; результаты проверки кратко записаны в отчёт исполнителя.

---

## 4. Критерии приемки и проверки
- Корневой `curl.exe -I http://localhost:8080/` возвращает 200 и отдаёт HTML frontend (раньше `/` не имел реального фронтенда).
- Фронтенд на `http://localhost:8080` и `http://localhost:3000` показывает форму: поле ввода, кнопку, пустую зону ответа.
- Вопрос отправляется на относительный `/api/ask` (в Network: тот же origin, без CORS и preflight); ответ и список источников отображаются под полем.
- Во время запроса поле и кнопка заблокированы; пустой или пробельный ввод не отправляется.
- Ошибки 422/501/502/500, недоступность backend (HTML-ответ nginx) и сетевые сбои показываются пользователю понятным сообщением; `Unexpected token '<'` и `[object Object]` не появляются.
- Таймаут клиента 310 с > таймаута backend 300 с; по таймауту — сообщение «Превышено время ожидания ответа».
- Ответ LLM показывается как plain text; `dangerouslySetInnerHTML` в `frontend/src` не используется; внешних URL и CDN нет (ADR-001).
- `cd frontend && npm ci && npm run build` проходит с нуля; `package-lock.json` закоммичен; версии без `^`/`~`.
- `npm run dev` на `:5173` работает с проксированием `/api` на `localhost:8000`.
- `docker-compose config` и `docker-compose up -d --build` проходят; все четыре сервиса `Up`; `docker-compose logs --tail=50 backend` без трейсбеков.
- `curl.exe -I http://localhost:3000/любой/путь` → 200 (SPA-фолбэк).
- Корневой `nginx.conf`, `docker-compose.yml`, `backend/*` не изменены; ограничения ADR-001 — ADR-009 не нарушены.
- Созданы ADR-010 и записи в `DECISIONS.md`, `docs/ai/architecture.md`, `AGENTS.md`, `ReadMe.md`; в них указано, что автотестов фронтенда нет (ручная проверка).
- Каждый шаг 1–6 принят только при выполнении всех его пунктов «Критерии выполнения».
