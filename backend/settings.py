import os

import yaml

CONFIG_PATH = os.getenv("CONFIG_PATH", "/app/config.yaml")


def load_config() -> dict:
    """Загрузка конфигурации из YAML-файла по пути CONFIG_PATH.

    Полную реализацию (Settings, load_settings) выполняет отдельный шаг.
    """
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)
