import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from boymoder_pet.updater import (
    build_update_script,
    check_for_updates,
    is_newer_version,
    parse_version,
)


class TestUpdater(unittest.TestCase):
    def test_version_parsing_and_comparison(self):
        self.assertEqual(parse_version("v0.2.10"), (0, 2, 10))
        self.assertEqual(parse_version("1.0"), (1, 0))
        self.assertTrue(is_newer_version("0.2.0", "0.1.0"))
        self.assertTrue(is_newer_version("v0.1.1", "0.1.0"))
        self.assertFalse(is_newer_version("0.1.0", "0.1.0"))
        self.assertFalse(is_newer_version("0.0.9", "0.1.0"))

    def test_build_update_script_git_vs_non_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            s_clone = build_update_script(root=root, repo_slug="akuur/Boymoder-ai-plugin")
            self.assertIn("git clone --depth 1 https://github.com/akuur/Boymoder-ai-plugin.git", s_clone)
            self.assertIn("install.sh", s_clone)

            (root / ".git").mkdir()
            s_pull = build_update_script(root=root, repo_slug="akuur/Boymoder-ai-plugin")
            self.assertIn("git pull --ff-only", s_pull)
            self.assertIn("./install.sh", s_pull)

    def test_fake_latest_override_and_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "update_check.json"
            with mock.patch.dict(os.environ, {"BOYMODER_FAKE_LATEST_VERSION": "0.2.0"}):
                info = check_for_updates(current_version="0.1.0", cache_path=cache)
                self.assertTrue(info.update_available)
                self.assertEqual(info.latest_version, "0.2.0")
                self.assertEqual(info.source, "env-override")

            cache.write_text(
                f'{{"checked_at": {time.time()}, "repo": "akuur/Boymoder-ai-plugin", "latest_version": "0.3.0", "release_url": ""}}',
                encoding="utf-8",
            )
            env_clean = {k: v for k, v in os.environ.items() if k != "BOYMODER_FAKE_LATEST_VERSION"}
            with mock.patch.dict(os.environ, env_clean, clear=True):
                with mock.patch("boymoder_pet.updater._fetch_latest_from_github") as m_fetch:
                    info2 = check_for_updates(
                        current_version="0.1.0",
                        cache_path=cache,
                        repo_slug="akuur/Boymoder-ai-plugin",
                    )
                    m_fetch.assert_not_called()
                    self.assertTrue(info2.update_available)
                    self.assertEqual(info2.latest_version, "0.3.0")
                    self.assertEqual(info2.source, "cache")


if __name__ == "__main__":
    unittest.main()
