"""配置持久化与路径工具。"""

from __future__ import annotations

import json
import os
import sys

APP_NAME = "macAndroidToolBox"
VERSION = "1.2.3"
BUNDLE_ID = "com.matb.macandroidtoolbox"

DEFAULTS = {
    "adb_path": "",
    "fastboot_path": "",
    "edl_path": "",
    "confirm_destructive": True,
    "refresh_interval": 3,
    "autoscroll": True,
    "last_dir": os.path.expanduser("~"),
    "window": "1240x840",
    "theme": "dark",
}


def config_dir() -> str:
    if sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    elif os.name == "nt":
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    else:
        base = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
    path = os.path.join(base, APP_NAME)
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        path = os.path.expanduser("~")
    return path


def log_dir() -> str:
    path = os.path.join(config_dir(), "logs")
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        pass
    return path


CONFIG_PATH = os.path.join(config_dir(), "config.json")


class Config:
    def __init__(self) -> None:
        self._data = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                self._data.update({k: v for k, v in data.items() if k in DEFAULTS})
        except (OSError, ValueError):
            pass

    def save(self) -> None:
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as fh:
                json.dump(self._data, fh, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def get(self, key: str, default=None):
        return self._data.get(key, DEFAULTS.get(key, default))

    def set(self, key: str, value) -> None:
        self._data[key] = value
        self.save()

    def update(self, **kwargs) -> None:
        self._data.update(kwargs)
        self.save()

    def as_dict(self) -> dict:
        return dict(self._data)
