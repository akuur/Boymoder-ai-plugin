"""Read-only background watchers for Antigravity, Codex CLI, and OpenCode."""

from __future__ import annotations

import os
import re
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

from boymoder_pet.settings import Settings
from boymoder_pet.statefeed import AgentSession

MODEL_LINE_RE = re.compile(r"^last_selected_agent_model:\s*(\S+)", re.MULTILINE)


def _parse_timestamp(raw: object) -> float:
    if raw is None:
        return 0.0
    if isinstance(raw, (int, float)):
        val = float(raw)
        return val / 1000.0 if val > 1e12 else val
    text = str(raw).strip()
    if not text:
        return 0.0
    try:
        val = float(text)
        return val / 1000.0 if val > 1e12 else val
    except ValueError:
        pass
    try:
        iso = text.replace("Z", "+00:00")
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return 0.0


def find_running_pids(binary_names: tuple[str, ...]) -> list[tuple[str, int]]:
    """Scan /proc for matching command names without spawning subprocesses."""
    found: list[tuple[str, int]] = []
    targets = {b.lower() for b in binary_names}
    proc = Path("/proc")
    if not proc.exists():
        return found
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        try:
            cmdline_raw = (entry / "cmdline").read_bytes()
            if not cmdline_raw:
                continue
            parts = [p.decode("utf-8", errors="ignore") for p in cmdline_raw.split(b"\x00") if p]
            if not parts:
                continue
            exe = os.path.basename(parts[0]).lower()
            # Skip electron helper/renderer children or wrapper shells
            if exe in targets and not any(a.startswith("--type=") for a in parts[1:]):
                found.append((exe, pid))
        except OSError:
            continue
    return found


class AntigravityWatcher:
    """Watches Antigravity conversation_summaries.db read-only for active runs & subagents."""

    def __init__(
        self,
        db_path: Path | None = None,
        state_path: Path | None = None,
        stale_seconds: float = 300.0,
    ) -> None:
        gemini_dir = Path.home() / ".gemini" / "antigravity"
        self.db_path = db_path or (gemini_dir / "conversation_summaries.db")
        self.state_path = state_path or (gemini_dir / "antigravity_state.pbtxt")
        self.stale_seconds = stale_seconds
        self._was_running_ids: set[str] = set()
        self._celebrate_until: float = 0.0
        self._celebrate_detail: str = ""

    def _read_model(self) -> str:
        try:
            text = self.state_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return ""
        m = MODEL_LINE_RE.search(text)
        return m.group(1) if m else ""

    def poll(self, now: float | None = None) -> list[AgentSession]:
        if not self.db_path.exists():
            return []
        ts = now if now is not None else time.time()
        try:
            conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True, timeout=0.15)
        except sqlite3.Error:
            return []

        rows: list[tuple] = []
        try:
            cur = conn.execute(
                """
                SELECT conversation_id, title, status, not_fully_idle, killed,
                       last_modified_time, parent_conversation_id
                FROM conversation_summaries
                WHERE killed = 0
                ORDER BY last_modified_time DESC
                LIMIT 24
                """
            )
            rows = cur.fetchall()
        except sqlite3.Error:
            rows = []
        finally:
            conn.close()

        if not rows:
            return []

        model = self._read_model()
        running_parents: list[tuple[str, str, str, float]] = []
        running_children: list[dict[str, str]] = []
        running_ids: set[str] = set()
        latest_idle_title = ""

        for conv_id, title, status, not_fully_idle, _killed, mod_raw, parent_id in rows:
            mod_ts = _parse_timestamp(mod_raw)
            if mod_ts > 0 and (ts - mod_ts) > self.stale_seconds:
                continue
            status_str = str(status or "").upper()
            is_running = ("RUNNING" in status_str) or bool(not_fully_idle)
            needs_attention = ("WAIT" in status_str) or ("APPROV" in status_str) or ("CONFIRM" in status_str)
            clean_title = (str(title or "").strip() or "Antigravity task")[:48]
            cid = str(conv_id or "")
            pid_parent = str(parent_id or "").strip()

            if is_running or needs_attention:
                running_ids.add(cid)
                if pid_parent:
                    running_children.append(
                        {
                            "id": cid,
                            "role": clean_title[:22] or "Subagent",
                            "state": "attention" if needs_attention else "working",
                            "detail": clean_title,
                        }
                    )
                else:
                    state = "attention" if needs_attention else "working"
                    running_parents.append((cid, state, clean_title, mod_ts))
            elif cid in self._was_running_ids and not latest_idle_title:
                latest_idle_title = clean_title

        finished_now = self._was_running_ids - running_ids
        if finished_now and not running_parents and not running_children:
            self._celebrate_until = ts + 6.0
            self._celebrate_detail = latest_idle_title or "Task completed"

        self._was_running_ids = running_ids

        if running_parents:
            primary = running_parents[0]
            return [
                AgentSession(
                    provider="antigravity",
                    session_id=primary[0],
                    state=primary[1],
                    detail=primary[2],
                    model=model,
                    app="antigravity",
                    pid=0,
                    updated_at=primary[3] or ts,
                    subagents=running_children,
                )
            ]

        if running_children:
            return [
                AgentSession(
                    provider="antigravity",
                    session_id="subagents",
                    state="working",
                    detail=f"{len(running_children)} subagent(s) running",
                    model=model,
                    app="antigravity",
                    pid=0,
                    updated_at=ts,
                    subagents=running_children,
                )
            ]

        if ts < self._celebrate_until:
            return [
                AgentSession(
                    provider="antigravity",
                    session_id="celebrate",
                    state="celebrating",
                    detail=self._celebrate_detail,
                    model=model,
                    app="antigravity",
                    pid=0,
                    updated_at=ts,
                )
            ]

        return []


class CodexWatcher:
    """Lightweight read-only watcher for Codex CLI."""

    def __init__(self, state_db: Path | None = None) -> None:
        self.state_db = state_db or (Path.home() / ".codex" / "state_5.sqlite")

    def poll(self, now: float | None = None) -> list[AgentSession]:
        ts = now if now is not None else time.time()
        procs = find_running_pids(("codex",))
        if not procs:
            return []
        _, pid = procs[0]
        # If state_5.sqlite was modified within the last 8 seconds while codex runs, show working
        state = "idle"
        detail = "Codex session open"
        if self.state_db.exists():
            try:
                mtime = self.state_db.stat().st_mtime
                if (ts - mtime) <= 8.0:
                    state = "working"
                    detail = "Codex working"
            except OSError:
                pass
        return [
            AgentSession(
                provider="codex",
                session_id=f"proc-{pid}",
                state=state,
                detail=detail,
                app="codex",
                pid=pid,
                updated_at=ts,
            )
        ]


class OpenCodeWatcher:
    """Lightweight presence watcher for OpenCode (complemented by OpenCode plugin hooks)."""

    def poll(self, now: float | None = None) -> list[AgentSession]:
        ts = now if now is not None else time.time()
        procs = find_running_pids(("opencode",))
        if not procs:
            return []
        _, pid = procs[0]
        return [
            AgentSession(
                provider="opencode",
                session_id=f"proc-{pid}",
                state="idle",
                detail="OpenCode active",
                app="opencode",
                pid=pid,
                updated_at=ts,
            )
        ]


class WatcherManager:
    """Runs enabled zero-config background watchers."""

    def __init__(self) -> None:
        self.antigravity = AntigravityWatcher()
        self.codex = CodexWatcher()
        self.opencode = OpenCodeWatcher()

    def poll(self, settings: Settings, now: float | None = None) -> list[AgentSession]:
        sessions: list[AgentSession] = []
        if settings.watch_antigravity:
            sessions.extend(self.antigravity.poll(now=now))
        if settings.watch_codex:
            sessions.extend(self.codex.poll(now=now))
        if settings.watch_opencode:
            sessions.extend(self.opencode.poll(now=now))
        return sessions
