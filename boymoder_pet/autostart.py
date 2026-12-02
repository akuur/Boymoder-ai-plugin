"""Lightweight stdlib-only autostart & AI-agent process watcher for Boymoder Pet."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from boymoder_pet.paths import repo_root

WATCHED_AGENT_BINARIES: tuple[str, ...] = (
    "antigravity",
    "opencode",
    "codex",
    "claude",
    "cursor",
)

SYSTEMD_UNIT_NAME = "boymoder-pet-agents.service"
AGENTS_DESKTOP_NAME = "dev.akuur.BoymoderPetAgents.desktop"
LOGIN_DESKTOP_NAME = "dev.akuur.BoymoderPet.desktop"


@dataclass
class AutostartStatus:
    agents_enabled: bool
    agents_active: bool
    agents_backend: str
    login_enabled: bool
    detail: str


def resolve_launcher_command(home_dir: Path | None = None) -> str:
    """Return the best executable path to launch boymoder-pet."""
    home = home_dir or Path.home()
    local_bin = home / ".local" / "bin" / "boymoder-pet"
    if local_bin.is_file() and os.access(local_bin, os.X_OK):
        return str(local_bin)
    on_path = shutil.which("boymoder-pet")
    if on_path:
        return on_path
    return str(repo_root() / "bin" / "boymoder-pet")


def find_watched_agent_pids(proc_root: Path = Path("/proc")) -> dict[str, set[int]]:
    """Scan `/proc` cleanly for active AI agent binaries (pure stdlib, no subprocesses)."""
    found: dict[str, set[int]] = {}
    targets = set(WATCHED_AGENT_BINARIES)
    if not proc_root.exists():
        return found

    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        try:
            raw = (entry / "cmdline").read_bytes()
        except OSError:
            continue
        if not raw:
            continue
        parts = [p.decode("utf-8", errors="ignore") for p in raw.split(b"\x00") if p]
        if not parts:
            continue

        exe = os.path.basename(parts[0]).lower()
        if exe not in targets:
            continue

        args = parts[1:]
        # Skip Electron helper/renderer/zygote processes and Node sidecar loaders
        if any(a.startswith("--type=") or a.startswith("--import=") for a in args):
            continue
        # Skip always-on background OpenCode daemon service so manual Quit stays closed
        if exe == "opencode" and "serve" in args and "--service" in args:
            continue

        found.setdefault(exe, set()).add(pid)
    return found


def launch_pet_detached(launcher: str | None = None) -> bool:
    """Spawn `boymoder-pet run` detached in its own session."""
    cmd = launcher or resolve_launcher_command()
    try:
        subprocess.Popen(
            [cmd, "run"],
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )
        return True
    except OSError:
        return False


def systemd_user_available() -> bool:
    """Return True if `systemctl --user` is available and active."""
    if not shutil.which("systemctl"):
        return False
    try:
        proc = subprocess.run(
            ["systemctl", "--user", "is-system-running"],
            capture_output=True,
            text=True,
            timeout=2.0,
        )
        state = (proc.stdout or "").strip()
        return state in ("running", "degraded")
    except (OSError, subprocess.SubprocessError):
        return False


def _unit_path(home_dir: Path) -> Path:
    return home_dir / ".config" / "systemd" / "user" / SYSTEMD_UNIT_NAME


def _agents_desktop_path(home_dir: Path) -> Path:
    return home_dir / ".config" / "autostart" / AGENTS_DESKTOP_NAME


def _login_desktop_path(home_dir: Path) -> Path:
    return home_dir / ".config" / "autostart" / LOGIN_DESKTOP_NAME


def _render_systemd_unit(launcher_cmd: str) -> str:
    quoted = shlex.quote(launcher_cmd)
    return (
        "[Unit]\n"
        "Description=Boymoder Pet AI Agent Auto-Launcher\n"
        "After=graphical-session.target\n"
        "\n"
        "[Service]\n"
        "Type=simple\n"
        f"ExecStart={quoted} watch-agents\n"
        "Restart=on-failure\n"
        "RestartSec=5\n"
        "\n"
        "[Install]\n"
        "WantedBy=graphical-session.target\n"
    )


def _render_desktop_entry(name: str, comment: str, exec_cmd: str) -> str:
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Version=1.0\n"
        f"Name={name}\n"
        f"Comment={comment}\n"
        f"Exec={exec_cmd}\n"
        "Terminal=false\n"
        "NoDisplay=true\n"
        "X-GNOME-Autostart-enabled=true\n"
    )


def _run_systemctl_user(*args: str) -> tuple[bool, str]:
    try:
        proc = subprocess.run(
            ["systemctl", "--user", *args],
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        msg = (proc.stderr or proc.stdout or "").strip()
        return proc.returncode == 0, msg
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)


def set_auto_start_with_agents(
    enabled: bool,
    *,
    home_dir: Path | None = None,
    launcher: str | None = None,
    dry_run: bool = False,
) -> tuple[bool, str]:
    """Enable or disable background auto-start watcher when AI agents open."""
    home = home_dir or Path.home()
    cmd = launcher or resolve_launcher_command(home)
    unit_file = _unit_path(home)
    desktop_file = _agents_desktop_path(home)
    use_systemd = systemd_user_available()

    if enabled:
        if use_systemd:
            unit_file.parent.mkdir(parents=True, exist_ok=True)
            unit_file.write_text(_render_systemd_unit(cmd), encoding="utf-8")
            if desktop_file.exists():
                desktop_file.unlink(missing_ok=True)
            if dry_run:
                return True, f"Configured systemd unit {unit_file.name}"
            _run_systemctl_user("daemon-reload")
            ok, msg = _run_systemctl_user("enable", "--now", SYSTEMD_UNIT_NAME)
            if ok:
                return True, "Active via systemd user service"
            return False, msg or "Failed to enable systemd user service"

        desktop_file.parent.mkdir(parents=True, exist_ok=True)
        desktop_file.write_text(
            _render_desktop_entry(
                "Boymoder Pet Agent Watcher",
                "Auto-launch Boymoder Pet when AI coding agents start",
                f"{shlex.quote(cmd)} watch-agents",
            ),
            encoding="utf-8",
        )
        return True, "Enabled via XDG autostart watcher"

    # Disabling
    if not dry_run and use_systemd:
        _run_systemctl_user("disable", "--now", SYSTEMD_UNIT_NAME)
    if unit_file.exists():
        unit_file.unlink(missing_ok=True)
    if desktop_file.exists():
        desktop_file.unlink(missing_ok=True)
    if not dry_run and use_systemd:
        _run_systemctl_user("daemon-reload")
    return True, "Auto-start watcher disabled"


def set_start_on_login(
    enabled: bool,
    *,
    home_dir: Path | None = None,
    launcher: str | None = None,
) -> tuple[bool, str]:
    """Enable or disable launching Boymoder Pet directly on desktop login."""
    home = home_dir or Path.home()
    cmd = launcher or resolve_launcher_command(home)
    desktop_file = _login_desktop_path(home)

    if enabled:
        desktop_file.parent.mkdir(parents=True, exist_ok=True)
        desktop_file.write_text(
            _render_desktop_entry(
                "Boymoder Pet",
                "Desktop companion for AI coding agents",
                f"{shlex.quote(cmd)} run",
            ),
            encoding="utf-8",
        )
        return True, "Enabled desktop login autostart"

    if desktop_file.exists():
        desktop_file.unlink(missing_ok=True)
    return True, "Disabled desktop login autostart"


def inspect_autostart(
    home_dir: Path | None = None,
    *,
    check_systemd: bool = True,
) -> AutostartStatus:
    """Inspect current auto-start watcher and login autostart configuration."""
    home = home_dir or Path.home()
    unit_file = _unit_path(home)
    agents_desktop = _agents_desktop_path(home)
    login_desktop = _login_desktop_path(home)

    login_enabled = login_desktop.exists()
    agents_active = False
    agents_backend = "none"
    agents_enabled = False

    if unit_file.exists():
        agents_enabled = True
        agents_backend = "systemd"
        if check_systemd and systemd_user_available():
            ok_act, _ = _run_systemctl_user("is-active", "--quiet", SYSTEMD_UNIT_NAME)
            agents_active = ok_act
    elif agents_desktop.exists():
        agents_enabled = True
        agents_backend = "xdg"

    if agents_enabled:
        if agents_backend == "systemd":
            detail = "Running in background" if agents_active else "Service installed"
        else:
            detail = "XDG autostart active on next login"
    else:
        detail = "Off"

    return AutostartStatus(
        agents_enabled=agents_enabled,
        agents_active=agents_active,
        agents_backend=agents_backend,
        login_enabled=login_enabled,
        detail=detail,
    )
