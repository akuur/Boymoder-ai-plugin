"""Idempotent hook installers and status inspection for supported AI coding agents."""

from __future__ import annotations

import json
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from boymoder_pet.settings import Settings, atomic_write_json

HOOK_MARKER = "boymoder-pet"

OPENCODE_PLUGIN_SOURCE = """// Managed by Boymoder AI Plugin (boymoder-pet). Safe to delete via `boymoder-pet disconnect opencode`.
import { execFile } from "node:child_process";

function sendHook(state, detail = "") {
  const args = ["hook", "--provider", "opencode", state];
  if (detail) args.push("--detail", String(detail).slice(0, 80));
  try {
    execFile(__COMMAND__, args, { timeout: 1500 }, () => {});
  } catch {
    // Ignore errors so OpenCode never blocks on desktop pet updates
  }
}

export const BoymoderPetPlugin = async () => {
  sendHook("idle", "OpenCode connected");
  return {
    event: async ({ event }) => {
      const type = event?.type || "";
      if (type === "session.status") {
        const status = event?.properties?.status?.type || "";
        if (status === "busy") sendHook("working", "OpenCode working");
        else if (status === "idle") sendHook("celebrating", "Turn finished");
      } else if (type === "session.idle") {
        sendHook("celebrating", "Turn finished");
      } else if (type === "session.error") {
        sendHook("error", "OpenCode error");
      } else if (type === "permission.asked" || type === "permission.updated") {
        sendHook("attention", "Needs approval");
      }
    },
  };
};
"""


@dataclass
class ProviderStatus:
    id: str
    name: str
    detected: bool
    connected: bool
    mode: str
    detail: str
    can_toggle: bool = True


def _backup_file(path: Path) -> None:
    if path.exists():
        bak = path.with_name(path.name + ".boymoder-pet.bak")
        if not bak.exists():
            shutil.copy2(path, bak)


def _is_boymoder_hook_entry(entry: Any) -> bool:
    if isinstance(entry, dict):
        cmd = str(entry.get("command") or "")
        if HOOK_MARKER in cmd:
            return True
        hooks = entry.get("hooks")
        if isinstance(hooks, list):
            return any(_is_boymoder_hook_entry(h) for h in hooks)
    return False


def _resolve_command(command_path: str | None = None) -> str:
    if command_path:
        return command_path
    found = shutil.which("boymoder-pet")
    return found or "boymoder-pet"


# --- Claude Code (~/.claude/settings.json) ---

CLAUDE_HOOK_EVENTS = {
    "UserPromptSubmit": "thinking",
    "PreToolUse": "working",
    "Notification": "attention",
    "Stop": "celebrating",
    "SessionEnd": "off",
}


def inspect_claude(home_dir: Path | None = None) -> ProviderStatus:
    home = home_dir or Path.home()
    cfg_dir = home / ".claude"
    settings_path = cfg_dir / "settings.json"
    detected = cfg_dir.exists() or shutil.which("claude") is not None
    connected = False
    if settings_path.exists():
        try:
            data = json.loads(settings_path.read_text(encoding="utf-8"))
            hooks = data.get("hooks") or {}
            if isinstance(hooks, dict):
                for items in hooks.values():
                    if isinstance(items, list) and any(_is_boymoder_hook_entry(i) for i in items):
                        connected = True
                        break
        except (OSError, ValueError):
            pass
    return ProviderStatus(
        id="claude",
        name="Claude Code",
        detected=detected,
        connected=connected,
        mode="Hooks (~/.claude/settings.json)",
        detail="Connected via Claude Code lifecycle hooks" if connected else "Ready to install hooks",
    )


def connect_claude(command_path: str | None = None, home_dir: Path | None = None) -> str:
    home = home_dir or Path.home()
    cmd_bin = _resolve_command(command_path)
    settings_path = home / ".claude" / "settings.json"
    data: dict[str, Any] = {}
    if settings_path.exists():
        _backup_file(settings_path)
        data = json.loads(settings_path.read_text(encoding="utf-8"))
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        hooks = {}
        data["hooks"] = hooks
    for event_name, pet_state in CLAUDE_HOOK_EVENTS.items():
        lst = hooks.get(event_name)
        if not isinstance(lst, list):
            lst = []
        lst = [item for item in lst if not _is_boymoder_hook_entry(item)]
        lst.append(
            {
                "hooks": [
                    {
                        "type": "command",
                        "command": f"{cmd_bin} hook --provider claude {pet_state}",
                    }
                ]
            }
        )
        hooks[event_name] = lst
    atomic_write_json(settings_path, data)
    return f"Connected Claude Code hooks in {settings_path}"


def disconnect_claude(home_dir: Path | None = None) -> str:
    home = home_dir or Path.home()
    settings_path = home / ".claude" / "settings.json"
    if not settings_path.exists():
        return "Claude Code settings not found"
    _backup_file(settings_path)
    data = json.loads(settings_path.read_text(encoding="utf-8"))
    hooks = data.get("hooks")
    if isinstance(hooks, dict):
        for event_name in list(hooks.keys()):
            lst = hooks.get(event_name)
            if isinstance(lst, list):
                cleaned = [item for item in lst if not _is_boymoder_hook_entry(item)]
                if cleaned:
                    hooks[event_name] = cleaned
                else:
                    del hooks[event_name]
        if not hooks:
            del data["hooks"]
    atomic_write_json(settings_path, data)
    return f"Removed Boymoder hooks from {settings_path}"


# --- OpenCode (~/.config/opencode/plugins/boymoder-pet.js) ---

def inspect_opencode(home_dir: Path | None = None) -> ProviderStatus:
    home = home_dir or Path.home()
    cfg_dir = home / ".config" / "opencode"
    plugin_path = cfg_dir / "plugins" / "boymoder-pet.js"
    detected = cfg_dir.exists() or shutil.which("opencode") is not None
    connected = plugin_path.exists()
    return ProviderStatus(
        id="opencode",
        name="OpenCode",
        detected=detected,
        connected=connected,
        mode="Plugin + Process Watcher",
        detail="Plugin active in ~/.config/opencode/plugins/" if connected else "Process watcher active; plugin optional",
    )


def connect_opencode(command_path: str | None = None, home_dir: Path | None = None) -> str:
    home = home_dir or Path.home()
    cmd_bin = _resolve_command(command_path)
    plugin_path = home / ".config" / "opencode" / "plugins" / "boymoder-pet.js"
    plugin_path.parent.mkdir(parents=True, exist_ok=True)
    if plugin_path.exists():
        _backup_file(plugin_path)
    content = OPENCODE_PLUGIN_SOURCE.replace("__COMMAND__", json.dumps(cmd_bin))
    plugin_path.write_text(content, encoding="utf-8")
    return f"Installed OpenCode plugin at {plugin_path}"


def disconnect_opencode(home_dir: Path | None = None) -> str:
    home = home_dir or Path.home()
    plugin_path = home / ".config" / "opencode" / "plugins" / "boymoder-pet.js"
    if plugin_path.exists():
        plugin_path.unlink()
        return f"Removed OpenCode plugin {plugin_path}"
    return "OpenCode plugin not installed"


# --- Codex CLI (~/.codex/config.toml) ---

CODEX_NOTIFY_RE = re.compile(r"^notify\s*=.*$", re.MULTILINE)


def inspect_codex(home_dir: Path | None = None) -> ProviderStatus:
    home = home_dir or Path.home()
    cfg_dir = home / ".codex"
    cfg_file = cfg_dir / "config.toml"
    detected = cfg_dir.exists() or shutil.which("codex") is not None
    connected = False
    detail = "Process watcher active; notify hook optional"
    if cfg_file.exists():
        text = cfg_file.read_text(encoding="utf-8", errors="ignore")
        m = CODEX_NOTIFY_RE.search(text)
        if m and HOOK_MARKER in m.group(0):
            connected = True
            detail = "Connected via ~/.codex/config.toml notify hook"
        elif m:
            detail = "Custom notify hook already set; using read-only watcher"
    return ProviderStatus(
        id="codex",
        name="Codex CLI",
        detected=detected,
        connected=connected,
        mode="Notify Hook + Watcher",
        detail=detail,
    )


def connect_codex(command_path: str | None = None, home_dir: Path | None = None) -> str:
    home = home_dir or Path.home()
    cmd_bin = _resolve_command(command_path)
    cfg_dir = home / ".codex"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    cfg_file = cfg_dir / "config.toml"
    existing = cfg_file.read_text(encoding="utf-8") if cfg_file.exists() else ""
    m = CODEX_NOTIFY_RE.search(existing)
    if m and HOOK_MARKER not in m.group(0):
        return "Existing custom `notify` in ~/.codex/config.toml preserved; using read-only Codex watcher."
    if cfg_file.exists():
        _backup_file(cfg_file)
    notify_line = f'notify = [{json.dumps(cmd_bin)}, "hook", "--provider", "codex", "celebrating"]'
    if m:
        updated = CODEX_NOTIFY_RE.sub(notify_line, existing, count=1)
    else:
        # Insert top-level key before first [section] header so TOML stays valid at root
        section_match = re.search(r"^\[", existing, re.MULTILINE)
        if section_match:
            idx = section_match.start()
            updated = existing[:idx].rstrip() + ("\n" if existing[:idx].strip() else "") + notify_line + "\n\n" + existing[idx:]
        else:
            updated = (existing.rstrip() + "\n" if existing.strip() else "") + notify_line + "\n"
    cfg_file.write_text(updated, encoding="utf-8")
    return f"Connected Codex CLI notify hook in {cfg_file}"


def disconnect_codex(home_dir: Path | None = None) -> str:
    home = home_dir or Path.home()
    cfg_file = home / ".codex" / "config.toml"
    if not cfg_file.exists():
        return "Codex config not found"
    text = cfg_file.read_text(encoding="utf-8")
    m = CODEX_NOTIFY_RE.search(text)
    if not m or HOOK_MARKER not in m.group(0):
        return "Codex notify hook is not managed by Boymoder"
    _backup_file(cfg_file)
    updated = re.sub(r"^notify\s*=.*\n?", "", text, count=1, flags=re.MULTILINE)
    cfg_file.write_text(updated, encoding="utf-8")
    return f"Removed Boymoder notify hook from {cfg_file}"


# --- Cursor (~/.cursor/hooks.json) ---

CURSOR_HOOK_EVENTS = {
    "beforeSubmitPrompt": "thinking",
    "preToolUse": "working",
    "stop": "celebrating",
}


def inspect_cursor(home_dir: Path | None = None) -> ProviderStatus:
    home = home_dir or Path.home()
    cfg_dir = home / ".cursor"
    hooks_path = cfg_dir / "hooks.json"
    detected = cfg_dir.exists() or shutil.which("cursor") is not None
    connected = False
    if hooks_path.exists():
        try:
            data = json.loads(hooks_path.read_text(encoding="utf-8"))
            hooks = data.get("hooks") or {}
            if isinstance(hooks, dict):
                for items in hooks.values():
                    if isinstance(items, list) and any(_is_boymoder_hook_entry(i) for i in items):
                        connected = True
                        break
        except (OSError, ValueError):
            pass
    return ProviderStatus(
        id="cursor",
        name="Cursor",
        detected=detected,
        connected=connected,
        mode="Hooks (~/.cursor/hooks.json)",
        detail="Connected via Cursor hooks" if connected else "Ready to install hooks",
    )


def connect_cursor(command_path: str | None = None, home_dir: Path | None = None) -> str:
    home = home_dir or Path.home()
    cmd_bin = _resolve_command(command_path)
    hooks_path = home / ".cursor" / "hooks.json"
    data: dict[str, Any] = {"version": 1, "hooks": {}}
    if hooks_path.exists():
        _backup_file(hooks_path)
        data = json.loads(hooks_path.read_text(encoding="utf-8"))
    hooks = data.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        hooks = {}
        data["hooks"] = hooks
    for event_name, pet_state in CURSOR_HOOK_EVENTS.items():
        lst = hooks.get(event_name)
        if not isinstance(lst, list):
            lst = []
        lst = [item for item in lst if not _is_boymoder_hook_entry(item)]
        lst.append({"command": f"{cmd_bin} hook --provider cursor {pet_state}"})
        hooks[event_name] = lst
    atomic_write_json(hooks_path, data)
    return f"Connected Cursor hooks in {hooks_path}"


def disconnect_cursor(home_dir: Path | None = None) -> str:
    home = home_dir or Path.home()
    hooks_path = home / ".cursor" / "hooks.json"
    if not hooks_path.exists():
        return "Cursor hooks.json not found"
    _backup_file(hooks_path)
    data = json.loads(hooks_path.read_text(encoding="utf-8"))
    hooks = data.get("hooks")
    if isinstance(hooks, dict):
        for event_name in list(hooks.keys()):
            lst = hooks.get(event_name)
            if isinstance(lst, list):
                cleaned = [item for item in lst if not _is_boymoder_hook_entry(item)]
                if cleaned:
                    hooks[event_name] = cleaned
                else:
                    del hooks[event_name]
    atomic_write_json(hooks_path, data)
    return f"Removed Boymoder hooks from {hooks_path}"


# --- Antigravity (built-in zero-config watcher) ---

def inspect_antigravity(settings: Settings | None = None, home_dir: Path | None = None) -> ProviderStatus:
    home = home_dir or Path.home()
    agy_dir = home / ".gemini" / "antigravity"
    detected = agy_dir.exists() or os.path.exists("/opt/Antigravity/antigravity")
    enabled = True if settings is None else settings.watch_antigravity
    connected = detected and enabled
    return ProviderStatus(
        id="antigravity",
        name="Google Antigravity",
        detected=detected,
        connected=connected,
        mode="Built-in Read-Only Watcher",
        detail=(
            "Auto-detecting runs & subagents from ~/.gemini/antigravity/"
            if connected
            else ("Watcher paused in Behavior settings" if detected else "Antigravity data directory not found")
        ),
        can_toggle=False,
    )


PROVIDERS = ("antigravity", "opencode", "codex", "claude", "cursor")


def inspect_all(settings: Settings | None = None, home_dir: Path | None = None) -> list[ProviderStatus]:
    return [
        inspect_antigravity(settings=settings, home_dir=home_dir),
        inspect_opencode(home_dir=home_dir),
        inspect_codex(home_dir=home_dir),
        inspect_claude(home_dir=home_dir),
        inspect_cursor(home_dir=home_dir),
    ]


def connect_provider(provider: str, command_path: str | None = None, home_dir: Path | None = None) -> str:
    p = provider.strip().lower()
    if p == "claude":
        return connect_claude(command_path=command_path, home_dir=home_dir)
    if p == "opencode":
        return connect_opencode(command_path=command_path, home_dir=home_dir)
    if p == "codex":
        return connect_codex(command_path=command_path, home_dir=home_dir)
    if p == "cursor":
        return connect_cursor(command_path=command_path, home_dir=home_dir)
    if p == "antigravity":
        return "Google Antigravity uses the built-in zero-config watcher (no config edits needed)."
    raise ValueError(f"Unknown provider: {provider}")


def disconnect_provider(provider: str, home_dir: Path | None = None) -> str:
    p = provider.strip().lower()
    if p == "claude":
        return disconnect_claude(home_dir=home_dir)
    if p == "opencode":
        return disconnect_opencode(home_dir=home_dir)
    if p == "codex":
        return disconnect_codex(home_dir=home_dir)
    if p == "cursor":
        return disconnect_cursor(home_dir=home_dir)
    if p == "antigravity":
        return "Google Antigravity uses a read-only watcher; disable it in Behavior settings if desired."
    raise ValueError(f"Unknown provider: {provider}")
