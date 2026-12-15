"""Индексатор: парсер -> Ollama (эмбеддинги) -> Qdrant (ADR-005).

Каноничный пайплайн ADR-005: Парсер -> Backend -> Ollama -> Backend -> Qdrant.
Директория документов (`/data/md`) монтируется read-only (ADR-006/ADR-008):
здесь только `os.walk`, `open(..., "r")` и `hashlib` — никаких записей.

Имена моделей и подключения берутся из `backend/config.yaml` через
`settings.load_settings()`, без хардкода в коде.

Инкрементальность: sha256 содержимого файла сравнивается с
`metadata.file_hash` существующих точек в Qdrant:
- совпал     -> файл пропускается (skipped);
- изменился  -> старые точки файла удаляются, записываются новые;
- файл пропал из каталога -> его точки удаляются.
"""

import hashlib
import os
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import requests
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchValue,
    PointStruct,
    VectorParams,
)

from parser.chunker import chunk_file
from settings import load_settings

# --- Константы пайплайна ---------------------------------------------------

EMBED_BATCH_SIZE = 32
EMBED_MAX_RETRIES = 3
VECTOR_SIZE = 768
MD_SUFFIX = ".md"


class EmbeddingError(Exception):
    """Ошибка получения эмбеддингов от Ollama (API маппит в HTTP 502)."""


@dataclass
class IndexReport:
    """Итог инкрементальной индексации каталога."""

    indexed_files: int = 0
    skipped_files: int = 0
    deleted_files: int = 0
    chunks: int = 0
    errors: List[str] = field(default_factory=list)


# --- Ленивые клиенты (без сетевых вызовов на уровне модуля) ----------------

_client: Optional[QdrantClient] = None


def _get_client() -> QdrantClient:
    """Ленивый Qdrant-клиент из настроек; тесты подменяют через monkeypatch."""
    global _client
    if _client is None:
        s = _get_settings()
        _client = QdrantClient(host=s.qdrant.host, port=s.qdrant.port)
    return _client


def _get_settings():
    """Настройки из config.yaml; вызывается лениво, чтобы тесты могли мокать."""
    return load_settings()


def _reset_client() -> None:
    """Сбросить закешированный клиент (для тестов и смены конфигурации)."""
    global _client
    _client = None


def _path_filter(path: str) -> Filter:
    """Фильтр точек Qdrant по пути файла в payload.metadata.path."""
    return Filter(
        must=[FieldCondition(key="metadata.path", match=MatchValue(value=path))]
    )


# --- Коллекция ---------------------------------------------------------------


def ensure_collection() -> None:
    """Создать коллекцию (768 / Cosine), если её нет. Повторный вызов — no-op."""
    client = _get_client()
    s = _get_settings()
    if not client.collection_exists(collection_name=s.qdrant.collection):
        client.create_collection(
            collection_name=s.qdrant.collection,
            vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
        )


# --- Эмбеддинги --------------------------------------------------------------


def embed(texts: List[str]) -> List[List[float]]:
    """Эмбеддинги через Ollama `/api/embed`: батчи по 32, до 3 ретраев.

    Модель берётся из настроек (`ollama.model`), не хардкодится.
    После трёх неудачных попыток батча поднимается последнее исключение
    (`requests.RequestException` или `EmbeddingError`), которое API
    превращает в HTTP 502.
    """
    if not texts:
        return []

    s = _get_settings()
    url = f"{s.ollama.base_url}/api/embed"  # base_url уже содержит порт
    vectors: List[List[float]] = []
    for start in range(0, len(texts), EMBED_BATCH_SIZE):
        batch = texts[start : start + EMBED_BATCH_SIZE]
        vectors.extend(_embed_batch(url, s.ollama.model, batch))
    return vectors


def _embed_batch(url: str, model: str, batch: List[str]) -> List[List[float]]:
    """Один батч с ретраями; возвращает список векторов в порядке входа."""
    last_exc: Optional[Exception] = None
    for _ in range(EMBED_MAX_RETRIES):
        try:
            response = requests.post(
                url,
                json={"model": model, "input": batch},
                timeout=30,
            )
            response.raise_for_status()
            data = response.json()
            batch_vectors = data.get("embeddings")
            if not isinstance(batch_vectors, list) or len(batch_vectors) != len(batch):
                last_exc = EmbeddingError(
                    f"Ollama вернула некорректный ответ /api/embed: {data!r}"
                )
                continue
            return batch_vectors
        except requests.exceptions.RequestException as exc:
            last_exc = exc
    if isinstance(last_exc, requests.exceptions.RequestException):
        raise EmbeddingError(f"Ollama недоступна после {EMBED_MAX_RETRIES} попыток: {last_exc}") from last_exc
    raise last_exc  # type: ignore[misc]


# --- Вспомогательное ---------------------------------------------------------


def _file_hash(path: str) -> str:
    """sha256 содержимого файла (файлы /data/md только читаются)."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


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


def _upsert_chunks(
    client: QdrantClient,
    collection: str,
    path: str,
    file_hash: str,
    text: str,
) -> int:
    """Чанкование -> эмбеддинги -> upsert точек. Возвращает число чанков."""
    chunks = chunk_file(path, text)
    if not chunks:
        return 0
    vectors = embed([c["content"] for c in chunks])
    points = [
        PointStruct(
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{path}#{c['chunk_idx']}")),
            vector=vector,
            payload={
                "content": c["content"],
                "metadata": {
                    "path": path,
                    "header": c["header"],
                    "chunk_idx": c["chunk_idx"],
                    "file_hash": file_hash,
                },
                "embedding": vector,
            },
        )
        for c, vector in zip(chunks, vectors)
    ]
    client.upsert(collection_name=collection, points=points)
    return len(points)


# --- Публичные операции ------------------------------------------------------


def index_directory(root: str) -> IndexReport:
    """Инкрементальная индексация каталога .md-файлов.

    - совпал sha256 -> пропуск;
    - изменился     -> удаление старых точек файла, запись новых;
    - файл пропал   -> удаление его точек из Qdrant.
    """
    ensure_collection()
    client = _get_client()
    s = _get_settings()
    collection = s.qdrant.collection
    report = IndexReport()

    seen_paths = set()
    md_files = []
    for dirpath, _dirnames, filenames in os.walk(root):
        for name in sorted(filenames):
            if name.lower().endswith(MD_SUFFIX):
                md_files.append(os.path.join(dirpath, name))

    for path in md_files:
        normalized = os.path.normpath(path)
        seen_paths.add(normalized)
        try:
            text = open(path, "r", encoding="utf-8").read()
            file_hash = _file_hash(path)
        except (OSError, UnicodeDecodeError) as exc:
            report.errors.append(f"{path}: {exc}")
            continue

        old_points = _existing_points(client, collection, path)
        old_hashes = {
            p.payload.get("metadata", {}).get("file_hash")
            for p in old_points
            if isinstance(p.payload, dict)
        }

        if old_points and file_hash in old_hashes:
            report.skipped_files += 1
            continue

        if old_points:
            client.delete(
                collection_name=collection,
                points_selector=FilterSelector(filter=_path_filter(path)),
            )

        try:
            report.chunks += _upsert_chunks(client, collection, path, file_hash, text)
        except (EmbeddingError, requests.exceptions.RequestException) as exc:
            report.errors.append(f"{path}: {exc}")
            continue
        report.indexed_files += 1

    # Файлы, исчезнувшие из каталога: удаляем их точки из Qdrant.
    for stale_path in _stored_paths(client, collection):
        if stale_path not in seen_paths:
            delete_file(stale_path)
            report.deleted_files += 1

    return report


def _stored_paths(client: QdrantClient, collection: str) -> List[str]:
    """Все уникальные metadata.path, сохранённые в коллекции."""
    paths = set()
    offset = None
    while True:
        points, offset = client.scroll(
            collection_name=collection,
            limit=256,
            offset=offset,
        )
        for p in points:
            if isinstance(p.payload, dict):
                stored = p.payload.get("metadata", {}).get("path")
                if stored:
                    paths.add(stored)
        if offset is None:
            break
    return sorted(paths)


def delete_file(path: str) -> int:
    """Удалить все точки файла (metadata.path == path). Возвращает число удалённых."""
    client = _get_client()
    s = _get_settings()
    old_points = _existing_points(client, s.qdrant.collection, path)
    if not old_points:
        return 0
    client.delete(
        collection_name=s.qdrant.collection,
        points_selector=FilterSelector(filter=_path_filter(path)),
    )
    return len(old_points)


def search(vector: List[float], limit: int = 5):
    """Векторный поиск по коллекции: query_points -> список points."""
    client = _get_client()
    s = _get_settings()
    response = client.query_points(
        collection_name=s.qdrant.collection,
        query=vector,
        limit=limit,
    )
    return response.points
