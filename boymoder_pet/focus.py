"""Best-effort desktop window focus helper for Hyprland, Sway, Niri, and KDE."""

from __future__ import annotations

import os
import shutil
import subprocess


def focus_agent_window(app_name: str, pid: int = 0) -> bool:
    """Try to raise the terminal/IDE hosting the active agent; return True if dispatched."""
    if os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") and shutil.which("hyprctl"):
        target = f"pid:{pid}" if pid > 0 else (app_name or "")
        if target:
            res = subprocess.run(
                ["hyprctl", "dispatch", "focuswindow", target],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=1.0,
                check=False,
            )
            if res.returncode == 0:
                return True

    if os.environ.get("SWAYSOCK") and shutil.which("swaymsg"):
        criteria = f"[pid={pid}]" if pid > 0 else f"[app_id={app_name}]"
        res = subprocess.run(
            ["swaymsg", criteria, "focus"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=1.0,
            check=False,
        )
        if res.returncode == 0:
            return True

    if shutil.which("kdotool"):
        args = ["kdotool", "search", "--pid", str(pid), "windowactivate"] if pid > 0 else ["kdotool", "search", "--name", app_name, "windowactivate"]
        res = subprocess.run(
            args,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=1.0,
            check=False,
        )
        if res.returncode == 0:
            return True

    return False
