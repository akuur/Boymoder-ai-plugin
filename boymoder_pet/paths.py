"""XDG-compliant directory and file paths with test-friendly env overrides."""

from __future__ import annotations

import os
from pathlib import Path

APP_SLUG = "boymoder-pet"


def repo_root() -> Path:
    """Return the package root directory (containing `packs/` and `data/`)."""
    return Path(__file__).resolve().parent.parent


def config_dir() -> Path:
    override = os.environ.get("BOYMODER_PET_CONFIG_DIR")
    if override:
        return Path(override)
    xdg = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(xdg) / APP_SLUG


def state_dir() -> Path:
    override = os.environ.get("BOYMODER_PET_STATE_DIR")
    if override:
        return Path(override)
    xdg = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(xdg) / APP_SLUG


def data_dir() -> Path:
    override = os.environ.get("BOYMODER_PET_DATA_DIR")
    if override:
        return Path(override)
    xdg = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(xdg) / APP_SLUG


def cache_dir() -> Path:
    override = os.environ.get("BOYMODER_PET_CACHE_DIR")
    if override:
        return Path(override)
    xdg = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(xdg) / APP_SLUG


def runtime_dir() -> Path:
    override = os.environ.get("BOYMODER_PET_RUNTIME_DIR")
    if override:
        return Path(override)
    xdg = os.environ.get("XDG_RUNTIME_DIR")
    if xdg:
        return Path(xdg)
    return state_dir()


def sessions_dir() -> Path:
    return state_dir() / "sessions"


def settings_file() -> Path:
    return config_dir() / "settings.json"


def stats_file() -> Path:
    return state_dir() / "stats.json"


def user_packs_dir() -> Path:
    return data_dir() / "packs"


def bundled_packs_dir() -> Path:
    return repo_root() / "packs"


def sfx_cache_dir() -> Path:
    return cache_dir() / "sfx"


def ipc_socket_path() -> Path:
    return runtime_dir() / f"{APP_SLUG}.sock"


def pid_file() -> Path:
    return runtime_dir() / f"{APP_SLUG}.pid"


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path
