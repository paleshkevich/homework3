"""Тесты конфигурации backend/settings.py (Шаг 3: Конфиг и env).

Запуск из корня репозитория: python -m pytest backend/tests/test_settings.py -v
"""
import importlib
import os
import sys
import textwrap

import pytest

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import settings  # noqa: E402

# Исключения и функции берём через settings.<name>: тест
# test_config_path_default_is_app_config перезагружает модуль, и имена,
# захваченные из модуля до перезагрузки, указывали бы на устаревший объект.


@pytest.fixture()
def config_path(tmp_path, monkeypatch):
    path = os.path.join(str(tmp_path), "config.yaml")
    monkeypatch.setattr(settings, "CONFIG_PATH", path)
    return path


def write_config(path: str, content: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(textwrap.dedent(content))


FULL_CONFIG = """
    ollama:
      host: host.docker.internal:11434
      model: embed-test-model
      llm_model: llm-test-model
    qdrant:
      host: qdrant:6333
      port: 6333
      collection: docs
    docs:
      path: /data/md
"""


def test_load_settings_returns_sections(config_path, monkeypatch):
    monkeypatch.delenv("OLLAMA_LLM_MODEL", raising=False)
    write_config(config_path, FULL_CONFIG)
    s = settings.load_settings()
    assert s.ollama.host == "host.docker.internal:11434"
    assert s.ollama.model == "embed-test-model"
    assert s.ollama.llm_model == "llm-test-model"
    assert s.qdrant.host == "qdrant"
    assert s.qdrant.port == 6333
    assert s.qdrant.collection == "docs"
    assert s.docs.path == "/data/md"


def test_env_overrides_llm_model(config_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_LLM_MODEL", "llama3:8b")
    write_config(config_path, FULL_CONFIG)
    s = settings.load_settings()
    assert s.ollama.llm_model == "llama3:8b"
    # модель эмбеддингов через env не переопределяется (ADR-009)
    assert s.ollama.model == "embed-test-model"


def test_empty_env_uses_yaml(config_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_LLM_MODEL", "")
    write_config(config_path, FULL_CONFIG)
    s = settings.load_settings()
    assert s.ollama.llm_model == "llm-test-model"


def test_unset_env_uses_yaml(config_path, monkeypatch):
    monkeypatch.delenv("OLLAMA_LLM_MODEL", raising=False)
    write_config(config_path, FULL_CONFIG)
    s = settings.load_settings()
    assert s.ollama.llm_model == "llm-test-model"


def test_missing_required_key_raises_with_key_name(config_path, monkeypatch):
    monkeypatch.delenv("OLLAMA_LLM_MODEL", raising=False)
    write_config(
        config_path,
        """
        ollama:
          host: host.docker.internal:11434
          model: embed-test-model
        qdrant:
          host: qdrant:6333
          port: 6333
        docs:
          path: /data/md
        """,
    )
    with pytest.raises(settings.ConfigError) as exc:
        settings.load_settings()
    assert "qdrant.collection" in str(exc.value)


def test_missing_top_level_section_raises(config_path, monkeypatch):
    monkeypatch.delenv("OLLAMA_LLM_MODEL", raising=False)
    write_config(
        config_path,
        """
        qdrant:
          host: qdrant:6333
          port: 6333
          collection: docs
        docs:
          path: /data/md
        """,
    )
    with pytest.raises(settings.ConfigError) as exc:
        settings.load_settings()
    assert "ollama.host" in str(exc.value) or "ollama" in str(exc.value)


def test_qdrant_url_no_duplicated_port(config_path, monkeypatch):
    monkeypatch.delenv("OLLAMA_LLM_MODEL", raising=False)
    write_config(config_path, FULL_CONFIG)
    s = settings.load_settings()
    assert s.qdrant.host == "qdrant"
    assert s.qdrant.url == "http://qdrant:6333"
    assert ":6333:6333" not in s.qdrant.url


def test_ollama_base_url(config_path, monkeypatch):
    monkeypatch.delenv("OLLAMA_LLM_MODEL", raising=False)
    write_config(config_path, FULL_CONFIG)
    s = settings.load_settings()
    assert s.ollama.base_url == "http://host.docker.internal:11434"


def test_config_path_default_is_app_config(monkeypatch):
    monkeypatch.delenv("CONFIG_PATH", raising=False)
    reloaded = importlib.reload(settings)
    try:
        assert reloaded.CONFIG_PATH == "/app/config.yaml"
    finally:
        importlib.reload(settings)  # вернуть исходное состояние модуля


def test_config_path_override(config_path, monkeypatch):
    assert settings.CONFIG_PATH == config_path
    write_config(config_path, FULL_CONFIG)
    monkeypatch.delenv("OLLAMA_LLM_MODEL", raising=False)
    assert settings.load_config()["qdrant"]["collection"] == "docs"


def test_missing_config_file_raises(config_path):
    if os.path.exists(config_path):
        os.remove(config_path)
    with pytest.raises(settings.ConfigError) as exc:
        settings.load_config()
    assert config_path in str(exc.value)


def test_load_config_compat_for_indexer(config_path, monkeypatch):
    monkeypatch.delenv("OLLAMA_LLM_MODEL", raising=False)
    write_config(config_path, FULL_CONFIG)
    config = settings.load_config()
    # indexer.py обращается к этим ключам напрямую через settings.load_config()
    assert config["qdrant"]["host"] and config["qdrant"]["port"]
    assert config["ollama"]["host"] and config["ollama"]["model"]
