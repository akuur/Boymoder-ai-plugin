"""Session state feed shared by CLI hooks and background agent watchers."""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from boymoder_pet.paths import ensure_dir, sessions_dir
from boymoder_pet.settings import atomic_write_json

VALID_STATES = ("idle", "thinking", "working", "attention", "celebrating", "error")
STATE_PRIORITY = {
    "idle": 0,
    "celebrating": 1,
    "thinking": 2,
    "working": 3,
    "error": 4,
    "attention": 5,
}
CELEBRATE_TTL_S = 6.5
ERROR_TTL_S = 18.0
SESSION_MAX_AGE_S = 12 * 3600
SAFE_TOKEN_RE = re.compile(r"[^A-Za-z0-9_.-]+")


def _safe_token(text: str, fallback: str = "default") -> str:
    cleaned = SAFE_TOKEN_RE.sub("_", (text or "").strip())
    return cleaned[:64] or fallback


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return True
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def detect_parent_app() -> tuple[str, int]:
    """Walk /proc ancestors (best-effort) to identify the terminal/IDE hosting an agent hook."""
    term_prog = os.environ.get("TERM_PROGRAM", "").strip()
    skip_names = {
        "sh", "bash", "zsh", "fish", "dash", "nu", "pwsh",
        "node", "python", "python3", "claude", "codex", "opencode",
        "tmux", "screen", "env", "npx", "bun", "boymoder-pet",
    }
    pid = os.getppid()
    seen: set[int] = set()
    best_name = term_prog
    best_pid = 0
    for _ in range(16):
        if pid <= 1 or pid in seen:
            break
        seen.add(pid)
        stat_path = Path(f"/proc/{pid}/stat")
        if not stat_path.exists():
            break
        try:
            raw = stat_path.read_text(encoding="utf-8", errors="ignore")
            lparen = raw.find("(")
            rparen = raw.rfind(")")
            if lparen < 0 or rparen < 0:
                break
            comm = raw[lparen + 1 : rparen]
            rest = raw[rparen + 2 :].split()
            ppid = int(rest[1])
        except (OSError, ValueError, IndexError):
            break
        if comm.lower() not in skip_names:
            if not best_name:
                best_name = comm
            best_pid = pid
            break
        pid = ppid
    return (best_name or "terminal", best_pid)


@dataclass
class AgentSession:
    provider: str
    session_id: str
    state: str
    detail: str = ""
    model: str = ""
    app: str = ""
    pid: int = 0
    updated_at: float = 0.0
    subagents: list[dict[str, str]] = field(default_factory=list)


@dataclass
class FeedSnapshot:
    state: str = "idle"
    detail: str = ""
    provider: str = ""
    model: str = ""
    app: str = ""
    pid: int = 0
    sessions: list[AgentSession] = field(default_factory=list)
    subagents: list[dict[str, str]] = field(default_factory=list)


def session_file_path(provider: str, session_id: str = "", base_dir: Path | None = None) -> Path:
    root = base_dir or sessions_dir()
    p = _safe_token(provider, "agent")
    sid = _safe_token(session_id or "default", "default")
    return root / f"{p}__{sid}.json"


def write_session_event(
    provider: str,
    state: str,
    *,
    detail: str = "",
    session_id: str = "",
    model: str = "",
    app: str = "",
    pid: int = 0,
    subagents: list[dict[str, str]] | None = None,
    base_dir: Path | None = None,
) -> Path:
    """Write or update a hook session state file atomically."""
    norm_state = state if state in VALID_STATES else "idle"
    if not app or pid <= 0:
        detected_app, detected_pid = detect_parent_app()
        app = app or detected_app
        if pid <= 0:
            pid = detected_pid
    payload = {
        "provider": provider.strip() or "agent",
        "session_id": session_id.strip() or "default",
        "state": norm_state,
        "detail": detail.strip()[:120],
        "model": model.strip()[:80],
        "app": app.strip()[:64],
        "pid": int(pid),
        "updated_at": time.time(),
        "subagents": subagents or [],
    }
    target = session_file_path(provider, session_id, base_dir=base_dir)
    ensure_dir(target.parent)
    atomic_write_json(target, payload)
    return target


def remove_session(provider: str, session_id: str = "", base_dir: Path | None = None) -> bool:
    target = session_file_path(provider, session_id, base_dir=base_dir)
    if target.exists():
        target.unlink()
        return True
    return False


def clear_all_sessions(base_dir: Path | None = None) -> int:
    root = base_dir or sessions_dir()
    if not root.exists():
        return 0
    count = 0
    for item in root.glob("*.json"):
        try:
            item.unlink()
            count += 1
        except OSError:
            pass
    return count


class StateFeed:
    """Aggregates disk session events and in-memory watcher sessions."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or sessions_dir()

    def read_disk_sessions(self, now: float | None = None) -> list[AgentSession]:
        ts = now if now is not None else time.time()
        if not self.base_dir.exists():
            return []
        active: list[AgentSession] = []
        for path in sorted(self.base_dir.glob("*.json")):
            try:
                raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            updated_at = float(raw.get("updated_at") or 0.0)
            age = ts - updated_at
            if age > SESSION_MAX_AGE_S:
                try:
                    path.unlink()
                except OSError:
                    pass
                continue
            pid = int(raw.get("pid") or 0)
            state = str(raw.get("state") or "idle")
            if state not in VALID_STATES:
                state = "idle"
            # Let brief celebrating/error notices linger even if parent CLI just exited.
            if pid > 0 and not _pid_alive(pid):
                if state in ("celebrating", "error") and age <= 10.0:
                    pass
                else:
                    try:
                        path.unlink()
                    except OSError:
                        pass
                    continue
            if state == "celebrating" and age > CELEBRATE_TTL_S:
                state = "idle"
            elif state == "error" and age > ERROR_TTL_S:
                state = "idle"
            sub_raw = raw.get("subagents")
            subagents = sub_raw if isinstance(sub_raw, list) else []
            active.append(
                AgentSession(
                    provider=str(raw.get("provider") or "agent"),
                    session_id=str(raw.get("session_id") or "default"),
                    state=state,
                    detail=str(raw.get("detail") or ""),
                    model=str(raw.get("model") or ""),
                    app=str(raw.get("app") or ""),
                    pid=pid,
                    updated_at=updated_at,
                    subagents=subagents,
                )
            )
        return active

    def resolve(self, extra_sessions: list[AgentSession] | None = None, now: float | None = None) -> FeedSnapshot:
        sessions = self.read_disk_sessions(now=now)
        if extra_sessions:
            sessions.extend(extra_sessions)
        if not sessions:
            return FeedSnapshot()

        winner = max(
            sessions,
            key=lambda s: (STATE_PRIORITY.get(s.state, 0), s.updated_at),
        )
        subagents: list[dict[str, str]] = []
        for s in sessions:
            for sub in s.subagents:
                if isinstance(sub, dict):
                    subagents.append(
                        {
                            "id": str(sub.get("id") or f"{s.provider}:{len(subagents)}"),
                            "role": str(sub.get("role") or sub.get("title") or "Helper"),
                            "state": str(sub.get("state") or "working"),
                            "detail": str(sub.get("detail") or ""),
                            "provider": s.provider,
                        }
                    )
            # If multiple distinct providers/sessions are running concurrently, surface secondary active ones
            if s is not winner and s.state in ("working", "thinking", "attention", "celebrating"):
                subagents.append(
                    {
                        "id": f"{s.provider}:{s.session_id}",
                        "role": s.provider.title(),
                        "state": s.state,
                        "detail": s.detail or s.provider,
                        "provider": s.provider,
                    }
                )

        return FeedSnapshot(
            state=winner.state,
            detail=winner.detail,
            provider=winner.provider,
            model=winner.model,
            app=winner.app,
            pid=winner.pid,
            sessions=sessions,
            subagents=subagents,
        )
