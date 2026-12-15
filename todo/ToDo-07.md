# ToDo-07: Почистить .gitignore

Приоритет: P1 (этап B: Гигиена) | Исполнитель: fast-coder | Статус: [ ] не начато

## Проблема

`.gitignore` в корне — типовой шаблон «на всё» с секциями для Java
(`*.class`, Maven `target/`, `pom.xml.*`), BlueJ (`*.ctxt`), J2ME
(`.mtj.tmp/`), Eclipse, Sublime, архивами и т.д. Стек проекта — Python
(backend) + JS/Vite (frontend) на Windows. Шум маскирует реально
важные правила (`data/md/`, `debug/`, `.env`, `dist/`, `prompts/*`)
и усложняет поддержку: непонятно, какие правила осознанные, какие —
хвосты генератора шаблона.

## Что делаем

Переписать `.gitignore` минимально достаточным набором для актуального
стека. Целевое содержимое (порядок групп сохранить):

```
# IDE / редакторы
.idea/
*.sublime*

# OS
.DS_*
Thumbs.db
[Dd]esktop.ini

# Локальные данные (не продукт)
data/md/
debug/
prompts/*
PLAN*.md

# Python
__pycache__/
*.pyc
.pytest_cache/
.venv/
venv/
.ruff_cache/
.env
!/.env.example

# Node / Vite
node_modules/
dist/

# Git-merge артефакты
*.orig
*.BACKUP.*
*.BASE.*
*.LOCAL.*
*.REMOTE.*
*_BACKUP_*.txt
*_BASE_*.txt
*_LOCAL_*.txt
*_REMOTE_*.txt

# Логи
*.log
```

Примечания:
- `!/.env.example` — исключение для коммитимого примера env (ADR-009).
- Правило `PLAN*.md` добавляется задачей ToDo-04 — здесь оставить его,
  если ToDo-04 уже выполнен, либо не добавлять, если он идёт позже
  (согласовать с оркестратором; безопасно добавить сразу).
- Перед коммитом проверить, что игнорируемое не потеряется:
  `git status` не должен показывать новые untracked-файлы, кроме
  ожидаемых.

## Файлы

- [MODIFY] `.gitignore` — полная замена содержимого.

## Ограничения

- Не «разигнорить» файлы, уже закоммиченные в git: замена шаблона не
  должна приводить к удалению отслеживаемых файлов из индекса.
- `data/md/`, `debug/`, `prompts/*`, `.env`, `dist/`, `node_modules/`
  обязаны остаться под игнором.
- `.env.example` обязан остаться коммитимым (`git check-ignore
  .env.example` → ошибка «не игнорируется» / пустой вывод).

## Критерии приёмки

- `git check-ignore .env data/md debug prompts` — каждый путь
  игнорируется.
- `git check-ignore .env.example` → не игнорируется (коммитится).
- `git status` чист после замены: не появились новые untracked-файлы
  из-за ослабления правил.
- `git ls-files` не изменился (ни один отслеживаемый файл не «выпал»).
- В `.gitignore` нет секций Java/Maven/BlueJ/J2ME/Eclipse.
