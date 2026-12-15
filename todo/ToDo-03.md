# ToDo-03: Пагинация scroll в _existing_points

Приоритет: P0 (этап A: Стабильность) | Исполнитель: deep-coder | Статус: [ ] не начато

## Проблема

`backend/vector_db/indexer.py::_existing_points` (строки ~168–175) читает
точки файла одним `client.scroll(..., limit=1000)` **без цикла по offset**.
Если файл разбит более чем на 1000 чанков (файл ~1,6 МБ символов при
`MAX_CHUNK_SIZE = 1600` в `parser/chunker.py`), хвост точек не читается:

- `metadata.file_hash` среди прочитанных не находится → файл считается
  «изменившимся» и **переиндексируется при каждом запуске**;
- решение о skip принимается по неполным данным.

Для сравнения: соседний `_stored_paths` (строки ~277–294) пагинируется
корректно (`limit=256`, цикл по offset до `None`). `_existing_points` —
тихая поломка инкрементальности на больших файлах.

## Что делаем

Переписать `_existing_points` по образцу `_stored_paths`:

```python
def _existing_points(client: QdrantClient, collection: str, path: str):
    """Все точки файла в Qdrant (id + metadata.file_hash) через scroll с пагинацией."""
    points = []
    offset = None
    while True:
        batch, offset = client.scroll(
            collection_name=collection,
            scroll_filter=_path_filter(path),
            limit=256,
            offset=offset,
        )
        points.extend(batch)
        if offset is None:
            break
    return points
```

Тест в `backend/tests/vector_db/test_indexer.py`: мок `FakeClient.scroll`
с существующей точкой (или несколькими) с `offset=None` при `limit=1` —
проверить, что все точки получены. Мок в тестах уже поддерживает
`scroll_filter` и `offset` (см. сигнатуру `FakeClient.scroll`), но всегда
возвращает `offset=None`: для проверки пагинации нужно научить его
отдавать точки частями и валидный offset между ними.

## Файлы

- [MODIFY] `backend/vector_db/indexer.py` — только функция
  `_existing_points`, остальной код не трогать.
- [MODIFY] `backend/tests/vector_db/test_indexer.py` — тест пагинации
  (частями по 1–2 точки с промежуточным offset).

## Ограничения

- ADR-002: Qdrant остаётся единственным хранилищем; payload-схема
  (`content`, `metadata`, `embedding`) не меняется.
- Инкрементальность (ограничение №5 AGENTS.md): смысл правки — именно её
  корректность на >1000 чанков.
- Аргументы `scroll` — именованные (`collection_name`, `scroll_filter`,
  `limit`, `offset`), как в соседнем коде.
- Инфраструктуру не трогаем.

## Критерии приёмки

- `python -m pytest backend/tests/vector_db -v` — все тесты зелёные,
  включая новый тест пагинации.
- Новый тест: `FakeClient` отдаёт точки файла двумя частями (первый
  scroll — часть + не-None offset, второй — остаток + `None`); вызов
  `_existing_points`/`index_directory` возвращает все точки, файл
  признаётся неизменённым (skipped), upsert не вызывается.
- Существующие сценарии инкрементальности (skip/изменение/удаление) не
  сломаны: соответствующие тесты зелёные без правок.
- В `indexer.py` не появилось операций записи в `/data/md`.
