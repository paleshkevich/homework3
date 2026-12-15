# ToDo-05: Дедупликация regex заголовков

Приоритет: P1 (этап B: Гигиена) | Исполнитель: fast-coder | Статус: [ ] не начато

## Проблема

Regex заголовка Markdown `_HEADING_RE` скопирован в два файла:

- `backend/parser/metadata.py` (строка 11) —
  `re.compile(r"^(#{1,6})\s+(.*\S)\s*$")`;
- `backend/parser/chunker.py` (строка 27) — идентичный.

Комментарий в `chunker.py` при этом заявляет «единый источник правил
заголовков» (при вызове `extract_metadata`), но само определение regex
продублировано: правка в одном месте тихо разъедется со вторым, и
`chunker` начнёт резать секции по правилам, отличным от тех, что
`extract_metadata` считает заголовком.

## Что делаем

Удалить `_HEADING_RE` из `chunker.py` и заменить прямые проверки
`_HEADING_RE.match(line)` на использование модуля `metadata`:

```python
from .metadata import extract_metadata
...
if extract_metadata(line)["level"] > 0:
    # строка — заголовок, секция закрывается
    ...
    header = extract_metadata(line)["header"]
```

Одна строка — один вызов `extract_metadata`, результат использовать и для
проверки уровня, и для текста заголовка (вызвать один раз, сохранить в
локальную переменную). Канонический regex живёт только в
`metadata.py::extract_metadata`.

Существующие тесты `backend/tests/parser/test_chunker.py` уже покрывают
разбиение по заголовкам и fenced-блоки — они должны остаться зелёными
без правок (поведение не меняется, меняется только внутренняя
структура).

## Файлы

- [MODIFY] `backend/parser/chunker.py` — удалить локальный `_HEADING_RE`
  и `_HEADING_RE.match`, использовать `extract_metadata`.

## Ограничения

- Поведение чанкера не меняется: это чистый рефакторинг (одинаковое
  поведение подтверждается тестами без их правок).
- `metadata.py` не менять (он и есть канонический источник).
- `vector_db/indexer.py` и API не затрагиваются.

## Критерии приёмки

- `grep -n "_HEADING_RE" backend/parser/*.py` находит совпадения только
  в `metadata.py`.
- `python -m pytest backend/tests/parser -v` — все тесты зелёные без
  правок в тестах.
- Двойной вызов `extract_metadata` на одну строку не остался (в цикле
  заголовок разбирается один раз).
