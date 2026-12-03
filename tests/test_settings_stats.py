import tempfile
import unittest
from pathlib import Path

from boymoder_pet.settings import Settings, load_settings, save_settings
from boymoder_pet.sounds import _ensure_wav
from boymoder_pet.stats import StatsTracker


class TestSettingsAndStats(unittest.TestCase):
    def test_settings_roundtrip_and_sanitization(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "settings.json"
            s = Settings(
                character="glegle-boba",
                party_mode=True,
                scale=1.5,
                wander_mode="active",
                sound_volume=0.75,
                ui_opacity=0.72,
                auto_start_with_agents=True,
                start_on_login=True,
            )
            save_settings(s, p)
            loaded = load_settings(p)
            self.assertEqual(loaded.character, "glegle-boba")
            self.assertTrue(loaded.party_mode)
            self.assertEqual(loaded.scale, 1.5)
            self.assertEqual(loaded.wander_mode, "active")
            self.assertEqual(loaded.sound_volume, 0.75)
            self.assertEqual(loaded.ui_opacity, 0.72)
            self.assertTrue(loaded.auto_start_with_agents)
            self.assertTrue(loaded.start_on_login)

            defaults = Settings()
            self.assertEqual(defaults.sound_volume, 0.5)
            self.assertEqual(defaults.ui_opacity, 0.86)
            self.assertFalse(defaults.auto_start_with_agents)

            bad = Settings.from_dict({"scale": 999, "wander_mode": "invalid", "ui_opacity": 0.1, "sound_volume": -0.2})
            self.assertEqual(bad.scale, 2.5)
            self.assertEqual(bad.wander_mode, "calm")
            self.assertEqual(bad.ui_opacity, 0.45)
            self.assertEqual(bad.sound_volume, 0.0)

            bad_high = Settings.from_dict({"ui_opacity": 2.5, "sound_volume": 1.8})
            self.assertEqual(bad_high.ui_opacity, 1.0)
            self.assertEqual(bad_high.sound_volume, 1.0)

            self.assertIsNone(_ensure_wav("pet", volume=0.0, out_dir=Path(tmp)))
            wav = _ensure_wav("pet", volume=0.5, out_dir=Path(tmp))
            self.assertIsNotNone(wav)
            self.assertTrue(wav.exists())

    def test_stats_tracker(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "stats.json"
            st = StatsTracker(path=p)
            st.inc("headpats", 3)
            st.flush()
            st2 = StatsTracker(path=p)
            self.assertEqual(st2.data.headpats, 3)
            st2.reset()
            self.assertEqual(st2.data.headpats, 0)


if __name__ == "__main__":
    unittest.main()
