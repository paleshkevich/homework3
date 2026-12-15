# ToDo-09: Кэширование настроек (load_settings)

Приоритет: P2 (этап C: Улучшения) | Исполнитель: deep-coder | Статус: [ ] не начато

## Проблема

`backend/settings.py::load_settings()` читает и парсит `config.yaml` с
диска при каждом вызове. Вызывается он часто: каждый HTTP-запрос
(`routes.py` зовёт в `health`, `index`, `ask`), плюс `indexer` при
каждом обращении к `_get_settings()` — на индексации 2720 файлов это
сотни повторных чтений одного файла. Файл небольшой, но это незапланированное
file I/O на каждый запрос и попустительство конкурентному чтению.

## Что делаем

Добавить кэширование результата с явной инвалидацией:

```python
_settings_cache: Optional[Settings] = None
_settings_lock = threading.Lock()

def load_settings() -> Settings:
    """Считать и закэшировать настройки; повторные вызовы — из кэша."""
    global _settings_cache
    if _settings_cache is not None:
        return _settings_cache
    with _settings_lock:
        if _settings_cache is None:
            _settings_cache = _build_settings()
        return _settings_cache

def reset_settings_cache() -> None:
    """Сброс кэша (тесты, смена CONFIG_PATH)."""
    global _settings_cache
    with _settings_lock:
        _settings_cache = None
```

Существующую логику разбора (`_require`, `_strip_port`, env-приоритет
`OLLAMA_LLM_MODEL`) вынести в приватную `_build_settings() -> Settings`
без изменений поведения.

Важные детали:
- Тесты, мокающие `load_settings` через `monkeypatch.setattr`, продолжат
  работать (замена функции целиком). Тесты, меняющие `CONFIG_PATH`,
  обязаны вызывать `reset_settings_cache()` — добавить в фикстуру
  `real_config` в `backend/tests/vector_db/test_indexer.py` и при
  необходимости в `test_settings.py`.
- `indexer._reset_client()` уже существует для сброса клиента —
  сброс настроек делает `_get_client()` пересоздание консистентным;
  продумать: `_get_client` использует кэшированные настройки, при
  `reset_settings_cache` + `_reset_client` поведение остаётся прежним.

## Файлы

- [MODIFY] `backend/settings.py` — кэш + `reset_settings_cache()`.
- [MODIFY] `backend/tests/test_settings.py` — тесты кэша (повторный
  вызов не читает файл; сброс перечитывает) + фикстура сброса.
- [MODIFY] `backend/tests/vector_db/test_indexer.py` — фикстура
  `real_config` сбрасывает кэш после подмены `CONFIG_PATH`.

## Ограничения

- Приоритет `OLLAMA_LLM_MODEL` > `config.yaml` сохраняется (ADR-009):
  env читается при построении; после старта контейнера env не меняется,
  кэш корректен. Это осознанный компромисс (как сейчас — «конфиг
  применяется при старте», рестарт контейнера применяет новый env).
- `CONFIG_PATH` читается при первом обращении (не на импорте) —
  мокабельность сохраняется.
- Поведение API не меняется: все эндпоинты возвращают то же.

## Критерии приёмки

- `python -m pytest backend/tests -v` — все тесты зелёные.
- Новый тест: два вызова `load_settings()` возвращают один объект
  (identity `is`), и повторный вызов не открывает файл (мок `open` или
  счётчик чтений через monkeypatch).
- Новый тест: `reset_settings_cache()` + изменённый `CONFIG_PATH` →
  настройки читаются заново.
- При индексации каталога на каждый файл выполняется ровно одно чтение
  config.yaml (можно проверить тестом со счётчиком `_build_settings`
  вызовов).
