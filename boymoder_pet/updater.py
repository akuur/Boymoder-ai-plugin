"""Automatic version checker and update script builder (pure stdlib)."""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from boymoder_pet import __version__
from boymoder_pet.paths import cache_dir, repo_root
from boymoder_pet.settings import atomic_write_json

DEFAULT_UPDATE_REPO = "akuur/Boymoder-ai-plugin"
CACHE_TTL_SECONDS = 6 * 3600

GITHUB_REMOTE_RE = re.compile(r"github\.com[:/](?P<slug>[^/\s]+/[^/\s]+?)(?:\.git)?/?$")
PYPROJECT_VERSION_RE = re.compile(r'^\s*version\s*=\s*["\']([^"\']+)["\']', re.MULTILINE)


@dataclass
class UpdateInfo:
    current_version: str
    latest_version: str
    update_available: bool
    update_script: str
    release_url: str = ""
    source: str = ""


def parse_version(ver: str) -> tuple[int, ...]:
    """Parse version text like 'v0.2.1' into a sortable tuple of ints."""
    clean = str(ver or "").strip().lstrip("vV")
    nums = [int(p) for p in re.findall(r"\d+", clean)]
    return tuple(nums) if nums else (0,)


def is_newer_version(latest: str, current: str) -> bool:
    """Return True if `latest` represents a strictly newer version than `current`."""
    lv = parse_version(latest)
    cv = parse_version(current)
    width = max(len(lv), len(cv))
    lv_pad = lv + (0,) * (width - len(lv))
    cv_pad = cv + (0,) * (width - len(cv))
    return lv_pad > cv_pad


def detect_git_repo_slug(root: Path | None = None) -> str:
    """Detect `owner/repo` from git origin if present, env override, or default slug."""
    env_repo = os.environ.get("BOYMODER_UPDATE_REPO", "").strip()
    if env_repo:
        return env_repo
    base = root or repo_root()
    if (base / ".git").exists():
        try:
            proc = subprocess.run(
                ["git", "-C", str(base), "remote", "get-url", "origin"],
                capture_output=True,
                text=True,
                timeout=1.5,
            )
            if proc.returncode == 0:
                m = GITHUB_REMOTE_RE.search(proc.stdout.strip())
                if m:
                    return m.group("slug")
        except (OSError, subprocess.SubprocessError):
            pass
    return DEFAULT_UPDATE_REPO


def build_update_script(root: Path | None = None, repo_slug: str | None = None) -> str:
    """Build a single-line shell command to update and reinstall Boymoder Pet."""
    base = root or repo_root()
    if (base / ".git").exists():
        return f"cd {shlex.quote(str(base))} && git pull --ff-only && ./install.sh"
    slug = (repo_slug or detect_git_repo_slug(base)).strip()
    return (
        f"git clone --depth 1 https://github.com/{slug}.git /tmp/boymoder-pet-update "
        "&& /tmp/boymoder-pet-update/install.sh && rm -rf /tmp/boymoder-pet-update"
    )


def _fetch_latest_from_github(slug: str, current_version: str, timeout: float) -> tuple[str, str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"boymoder-pet/{current_version}",
    }
    api_url = f"https://api.github.com/repos/{slug}/releases/latest"
    try:
        req = urllib.request.Request(api_url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
        tag = str(payload.get("tag_name") or payload.get("name") or "").strip().lstrip("vV")
        html_url = str(payload.get("html_url") or "").strip()
        if tag:
            return tag, html_url, "github-release"
    except (OSError, ValueError, urllib.error.URLError):
        pass

    raw_url = f"https://raw.githubusercontent.com/{slug}/main/pyproject.toml"
    try:
        req = urllib.request.Request(raw_url, headers={"User-Agent": headers["User-Agent"]})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read().decode("utf-8", errors="ignore")
        m = PYPROJECT_VERSION_RE.search(text)
        if m:
            ver = m.group(1).strip().lstrip("vV")
            return ver, f"https://github.com/{slug}", "github-pyproject"
    except (OSError, ValueError, urllib.error.URLError):
        pass

    return "", "", "offline"


def check_for_updates(
    *,
    current_version: str = __version__,
    cache_path: Path | None = None,
    repo_slug: str | None = None,
    root: Path | None = None,
    timeout: float = 3.5,
    force: bool = False,
) -> UpdateInfo:
    """Check whether a newer version exists; never raises on offline/404 errors."""
    base = root or repo_root()
    slug = (repo_slug or detect_git_repo_slug(base)).strip()
    script = build_update_script(base, slug)

    fake = os.environ.get("BOYMODER_FAKE_LATEST_VERSION", "").strip().lstrip("vV")
    if fake:
        return UpdateInfo(
            current_version=current_version,
            latest_version=fake,
            update_available=is_newer_version(fake, current_version),
            update_script=script,
            release_url=f"https://github.com/{slug}/releases",
            source="env-override",
        )

    cfile = cache_path or (cache_dir() / "update_check.json")
    now = time.time()
    if not force and cfile.exists():
        try:
            cached = json.loads(cfile.read_text(encoding="utf-8"))
            checked_at = float(cached.get("checked_at") or 0.0)
            if (now - checked_at) < CACHE_TTL_SECONDS and str(cached.get("repo") or "") == slug:
                latest = str(cached.get("latest_version") or current_version).strip().lstrip("vV")
                return UpdateInfo(
                    current_version=current_version,
                    latest_version=latest,
                    update_available=is_newer_version(latest, current_version),
                    update_script=script,
                    release_url=str(cached.get("release_url") or ""),
                    source="cache",
                )
        except (OSError, ValueError, TypeError):
            pass

    latest, release_url, source = _fetch_latest_from_github(slug, current_version, timeout)
    effective_latest = latest or current_version
    try:
        atomic_write_json(
            cfile,
            {
                "checked_at": now,
                "repo": slug,
                "latest_version": effective_latest,
                "release_url": release_url,
                "source": source,
            },
        )
    except OSError:
        pass

    return UpdateInfo(
        current_version=current_version,
        latest_version=effective_latest,
        update_available=bool(latest) and is_newer_version(effective_latest, current_version),
        update_script=script,
        release_url=release_url,
        source=source,
    )


def check_for_updates_async(
    callback: Callable[[UpdateInfo], None],
    **kwargs,
) -> threading.Thread:
    """Run `check_for_updates` in a daemon thread and invoke `callback(info)`."""

    def _worker() -> None:
        info = check_for_updates(**kwargs)
        callback(info)

    thread = threading.Thread(target=_worker, daemon=True, name="boymoder-update-check")
    thread.start()
    return thread
