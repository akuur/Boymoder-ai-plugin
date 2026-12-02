import json
import tempfile
import unittest
from pathlib import Path

from boymoder_pet.connectors import (
    connect_claude,
    connect_codex,
    connect_cursor,
    connect_opencode,
    disconnect_claude,
    disconnect_codex,
    disconnect_cursor,
    disconnect_opencode,
    inspect_claude,
    inspect_codex,
    inspect_cursor,
    inspect_opencode,
)


class TestConnectors(unittest.TestCase):
    def test_claude_connect_disconnect_preserves_other_hooks(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            cfg = home / ".claude" / "settings.json"
            cfg.parent.mkdir(parents=True)
            cfg.write_text(
                json.dumps({"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": "echo keep"}]}]}}),
                encoding="utf-8",
            )
            connect_claude(command_path="boymoder-pet", home_dir=home)
            self.assertTrue(inspect_claude(home).connected)
            self.assertTrue((home / ".claude" / "settings.json.boymoder-pet.bak").exists())

            disconnect_claude(home)
            self.assertFalse(inspect_claude(home).connected)
            saved = json.loads(cfg.read_text(encoding="utf-8"))
            self.assertEqual(saved["hooks"]["PreToolUse"][0]["hooks"][0]["command"], "echo keep")

    def test_opencode_codex_cursor_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            connect_opencode("boymoder-pet", home_dir=home)
            self.assertTrue(inspect_opencode(home).connected)
            disconnect_opencode(home)
            self.assertFalse(inspect_opencode(home).connected)

            (home / ".codex").mkdir(parents=True)
            (home / ".codex" / "config.toml").write_text("[features]\nfast = true\n", encoding="utf-8")
            connect_codex("boymoder-pet", home_dir=home)
            self.assertTrue(inspect_codex(home).connected)
            disconnect_codex(home)
            self.assertFalse(inspect_codex(home).connected)

            connect_cursor("boymoder-pet", home_dir=home)
            self.assertTrue(inspect_cursor(home).connected)
            disconnect_cursor(home)
            self.assertFalse(inspect_cursor(home).connected)


if __name__ == "__main__":
    unittest.main()
