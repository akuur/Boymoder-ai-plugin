import tempfile
import unittest
from pathlib import Path
from unittest import mock

from boymoder_pet.autostart import (
    AGENTS_DESKTOP_NAME,
    LOGIN_DESKTOP_NAME,
    SYSTEMD_UNIT_NAME,
    find_watched_agent_pids,
    inspect_autostart,
    set_auto_start_with_agents,
    set_start_on_login,
)


def _write_fake_proc(root: Path, pid: int, argv: list[str]) -> None:
    pdir = root / str(pid)
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / "cmdline").write_bytes(b"\x00".join(a.encode("utf-8") for a in argv) + b"\x00")


class TestAutostart(unittest.TestCase):
    def test_find_watched_agent_pids_filters_helpers_and_service(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = Path(tmp)
            _write_fake_proc(proc, 1001, ["/opt/Antigravity/antigravity"])
            _write_fake_proc(proc, 1002, ["/opt/Antigravity/antigravity", "--type=renderer", "--ozone"])
            _write_fake_proc(proc, 1003, ["/opt/Antigravity/antigravity", "--import=file:///sidecar.js", "main.mjs"])
            _write_fake_proc(proc, 2001, ["/usr/bin/opencode", "serve", "--service"])
            _write_fake_proc(proc, 2002, ["/usr/bin/opencode"])
            _write_fake_proc(proc, 3001, ["/usr/bin/codex", "--full-auto"])
            _write_fake_proc(proc, 4001, ["/usr/bin/python3", "boymoder-pet"])

            found = find_watched_agent_pids(proc_root=proc)
            self.assertEqual(found.get("antigravity"), {1001})
            self.assertEqual(found.get("opencode"), {2002})
            self.assertEqual(found.get("codex"), {3001})
            self.assertNotIn("python3", found)

    def test_systemd_and_xdg_autostart_files_in_temp_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            with mock.patch("boymoder_pet.autostart.systemd_user_available", return_value=True):
                ok, _ = set_auto_start_with_agents(
                    True, home_dir=home, launcher="/tmp/boymoder-pet", dry_run=True
                )
                self.assertTrue(ok)
                unit = home / ".config" / "systemd" / "user" / SYSTEMD_UNIT_NAME
                self.assertTrue(unit.exists())
                text = unit.read_text(encoding="utf-8")
                self.assertIn("watch-agents", text)
                self.assertIn("/tmp/boymoder-pet", text)

                st = inspect_autostart(home_dir=home, check_systemd=False)
                self.assertTrue(st.agents_enabled)
                self.assertEqual(st.agents_backend, "systemd")

                ok2, _ = set_auto_start_with_agents(False, home_dir=home, dry_run=True)
                self.assertTrue(ok2)
                self.assertFalse(unit.exists())

            with mock.patch("boymoder_pet.autostart.systemd_user_available", return_value=False):
                ok3, _ = set_auto_start_with_agents(
                    True, home_dir=home, launcher="/tmp/boymoder-pet", dry_run=True
                )
                self.assertTrue(ok3)
                desk = home / ".config" / "autostart" / AGENTS_DESKTOP_NAME
                self.assertTrue(desk.exists())
                self.assertIn("watch-agents", desk.read_text(encoding="utf-8"))

                st2 = inspect_autostart(home_dir=home, check_systemd=False)
                self.assertTrue(st2.agents_enabled)
                self.assertEqual(st2.agents_backend, "xdg")

    def test_start_on_login_desktop_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            ok, _ = set_start_on_login(True, home_dir=home, launcher="/tmp/boymoder-pet")
            self.assertTrue(ok)
            desk = home / ".config" / "autostart" / LOGIN_DESKTOP_NAME
            self.assertTrue(desk.exists())
            self.assertIn("Exec=/tmp/boymoder-pet run", desk.read_text(encoding="utf-8"))
            self.assertTrue(inspect_autostart(home_dir=home, check_systemd=False).login_enabled)

            set_start_on_login(False, home_dir=home)
            self.assertFalse(desk.exists())
            self.assertFalse(inspect_autostart(home_dir=home, check_systemd=False).login_enabled)


if __name__ == "__main__":
    unittest.main()
