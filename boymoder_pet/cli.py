"""Fast stdlib-only CLI for Boymoder AI Plugin; imports GTK only for GUI subcommands."""

from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import sys
import time
from pathlib import Path

from boymoder_pet import __version__
from boymoder_pet.autostart import find_watched_agent_pids, launch_pet_detached
from boymoder_pet.connectors import (
    PROVIDERS,
    connect_provider,
    disconnect_provider,
    inspect_all,
)
from boymoder_pet.packs import discover_packs
from boymoder_pet.paths import ipc_socket_path, pid_file
from boymoder_pet.settings import load_settings
from boymoder_pet.statefeed import (
    VALID_STATES,
    StateFeed,
    remove_session,
    write_session_event,
)
from boymoder_pet.watchers import WatcherManager


def _send_ipc(cmd: dict) -> bool:
    sock_path = ipc_socket_path()
    if not sock_path.exists():
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
            conn.settimeout(1.0)
            conn.connect(str(sock_path))
            conn.sendall((json.dumps(cmd) + "\n").encode("utf-8"))
        return True
    except OSError:
        return False


def _cmd_hook(args: argparse.Namespace) -> int:
    state = args.state.lower().strip()
    if state in ("off", "end", "stop_session", "remove"):
        remove_session(args.provider, args.session)
        return 0
    if state not in VALID_STATES:
        print(f"Invalid state '{state}'. Valid: {', '.join(VALID_STATES)}, off", file=sys.stderr)
        return 2
    write_session_event(
        provider=args.provider,
        state=state,
        detail=args.detail or "",
        session_id=args.session or "default",
        model=args.model or "",
        app=args.app or "",
        pid=args.pid or 0,
    )
    if load_settings().auto_start_with_agents and not _send_ipc({"cmd": "ping"}):
        launch_pet_detached()
    return 0


def _cmd_connect(args: argparse.Namespace) -> int:
    targets = [p for p in PROVIDERS if p != "antigravity"] if args.provider == "all" else [args.provider]
    for p in targets:
        try:
            print(connect_provider(p, command_path=args.command))
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
    return 0


def _cmd_disconnect(args: argparse.Namespace) -> int:
    targets = [p for p in PROVIDERS if p != "antigravity"] if args.provider == "all" else [args.provider]
    for p in targets:
        try:
            print(disconnect_provider(p))
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    settings = load_settings()
    packs = discover_packs()
    watchers = WatcherManager()
    watcher_sessions = watchers.poll(settings)
    snap = StateFeed().resolve(extra_sessions=watcher_sessions)
    providers = inspect_all(settings=settings)
    daemon_running = _send_ipc({"cmd": "ping"})

    if args.json:
        payload = {
            "version": __version__,
            "daemon_running": daemon_running,
            "character": settings.character,
            "party_mode": settings.party_mode,
            "packs": sorted(packs.keys()),
            "resolved": {
                "state": snap.state,
                "provider": snap.provider,
                "detail": snap.detail,
                "model": snap.model,
                "subagents": snap.subagents,
            },
            "providers": [
                {
                    "id": p.id,
                    "name": p.name,
                    "detected": p.detected,
                    "connected": p.connected,
                    "mode": p.mode,
                    "detail": p.detail,
                }
                for p in providers
            ],
        }
        print(json.dumps(payload, indent=2))
        return 0

    print(f"Boymoder Pet v{__version__} ({'running' if daemon_running else 'stopped'})")
    print(f"Character: {settings.character} | Party: {settings.party_mode} | Scale: {settings.scale}x | Packs: {len(packs)}")
    print(f"Current State: {snap.state}" + (f" [{snap.provider}] {snap.detail}" if snap.provider else ""))
    if snap.subagents:
        print(f"Active Subagents: {len(snap.subagents)}")
    print("\nAI Agents:")
    for p in providers:
        badge = "CONNECTED" if p.connected else ("DETECTED" if p.detected else "absent")
        print(f"  - {p.name:<20} [{badge}] ({p.mode}) — {p.detail}")
    return 0


def _cmd_demo(args: argparse.Namespace) -> int:
    if args.state:
        write_session_event("demo", args.state, detail=f"Demo: {args.state}", session_id="demo")
        print(f"Triggered demo state: {args.state}")
        return 0
    states = [("thinking", "Planning changes..."), ("working", "Editing files..."), ("attention", "Need approval!"), ("celebrating", "All tests passed!"), ("error", "Oops, typo!")]
    for st, msg in states:
        write_session_event("demo", st, detail=msg, session_id="demo")
        print(f"Demo -> {st}: {msg}")
        time.sleep(2.5)
    remove_session("demo", "demo")
    print("Demo finished (idle)")
    return 0


def _cmd_watch_agents(args: argparse.Namespace) -> int:
    """Lightweight stdlib loop that starts Boymoder Pet when AI agent processes appear."""
    interval = max(1.0, float(args.interval))
    known_pids: dict[str, set[int]] = {}
    first_poll = True
    poll_count = 0

    while True:
        settings = load_settings()
        if not settings.auto_start_with_agents:
            return 0

        current_pids = find_watched_agent_pids()
        has_any = any(bool(pids) for pids in current_pids.values())
        has_new = any(
            bool(pids - known_pids.get(exe, set()))
            for exe, pids in current_pids.items()
        )

        if ((first_poll and has_any) or has_new) and not _send_ipc({"cmd": "ping"}):
            launch_pet_detached()

        known_pids = {exe: set(pids) for exe, pids in current_pids.items()}
        first_poll = False
        poll_count += 1
        if args.once:
            return 0
        time.sleep(interval)


def _cmd_stop(_args: argparse.Namespace) -> int:
    if _send_ipc({"cmd": "quit"}):
        print("Stopped Boymoder Pet.")
        return 0
    pf = pid_file()
    if pf.exists():
        try:
            pid = int(pf.read_text(encoding="utf-8").strip())
            os.kill(pid, signal.SIGTERM)
            print(f"Sent SIGTERM to PID {pid}.")
            return 0
        except (OSError, ValueError):
            pass
    print("Boymoder Pet is not running.")
    return 0


def _cmd_settings(_args: argparse.Namespace) -> int:
    if _send_ipc({"cmd": "open_settings"}):
        return 0
    from boymoder_pet.settingswin import run_standalone_settings

    return run_standalone_settings()


def _cmd_run(args: argparse.Namespace) -> int:
    if not args.smoke_test and _send_ipc({"cmd": "ping"}):
        if args.open_settings:
            _send_ipc({"cmd": "open_settings"})
        else:
            print("Boymoder Pet is already running.")
        return 0
    from boymoder_pet.app import run_app

    return run_app(
        smoke_test=args.smoke_test,
        debug=args.debug,
        monitor=args.monitor,
        open_settings=args.open_settings,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="boymoder-pet", description="Boymoder & Glegle AI desktop pet")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_run = sub.add_parser("run", help="Start the desktop pet overlay")
    p_run.add_argument("--smoke-test", action="store_true", help="Initialize overlay, render frames, print diagnostics, and exit")
    p_run.add_argument("--debug", action="store_true", help="Verbose logging")
    p_run.add_argument("--monitor", default="", help="Preferred monitor connector name (e.g. DP-1)")
    p_run.add_argument("--open-settings", action="store_true", help="Open the settings window on startup")

    p_hook = sub.add_parser("hook", help="Write an AI agent state event (fast, non-GTK)")
    p_hook.add_argument("--provider", required=True, help="Agent provider name (claude, opencode, codex, cursor, ...)")
    p_hook.add_argument("--detail", default="", help="Short status text for the speech bubble")
    p_hook.add_argument("--session", default="default", help="Session identifier")
    p_hook.add_argument("--model", default="", help="Optional model name")
    p_hook.add_argument("--app", default="", help="Host terminal or IDE name")
    p_hook.add_argument("--pid", type=int, default=0, help="Host terminal/IDE PID")
    p_hook.add_argument("state", help=f"One of: {', '.join(VALID_STATES)}, off")

    p_conn = sub.add_parser("connect", help="Install agent hooks safely with .bak backups")
    p_conn.add_argument("provider", choices=[*PROVIDERS, "all"], help="Provider to connect or 'all'")
    p_conn.add_argument("--command", default="", help="Override boymoder-pet executable path")

    p_disc = sub.add_parser("disconnect", help="Remove managed agent hooks")
    p_disc.add_argument("provider", choices=[*PROVIDERS, "all"], help="Provider to disconnect or 'all'")

    p_stat = sub.add_parser("status", help="Show daemon, character packs, and agent status")
    p_stat.add_argument("--json", action="store_true", help="Output machine-readable JSON")

    p_demo = sub.add_parser("demo", help="Cycle or trigger demo pet states")
    p_demo.add_argument("--state", choices=list(VALID_STATES), default="", help="Trigger a single state")

    sub.add_parser("settings", help="Open the Settings & Characters window")
    sub.add_parser("stop", help="Stop the running Boymoder Pet daemon")

    p_watch = sub.add_parser("watch-agents", help="Background watcher to launch pet when AI agents open")
    p_watch.add_argument("--interval", type=float, default=2.5, help="Poll interval in seconds")
    p_watch.add_argument("--once", action="store_true", help="Run a single check and exit")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cmd = args.command or "run"
    if cmd == "run":
        if not hasattr(args, "smoke_test"):
            args = parser.parse_args(["run", *(argv or [])])
        return _cmd_run(args)
    if cmd == "hook":
        return _cmd_hook(args)
    if cmd == "connect":
        return _cmd_connect(args)
    if cmd == "disconnect":
        return _cmd_disconnect(args)
    if cmd == "status":
        return _cmd_status(args)
    if cmd == "demo":
        return _cmd_demo(args)
    if cmd == "settings":
        return _cmd_settings(args)
    if cmd == "stop":
        return _cmd_stop(args)
    if cmd == "watch-agents":
        return _cmd_watch_agents(args)
    parser.print_help()
    return 1
