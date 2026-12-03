import unittest

from boymoder_pet.packs import discover_packs
from boymoder_pet.pet_actor import PetActor
from boymoder_pet.physics import MonitorRect
from boymoder_pet.settings import Settings


class TestPacks(unittest.TestCase):
    def test_bundled_packs_load_and_resolve(self):
        packs = discover_packs()
        for expected in ("boymoder", "astolfo", "glegle-boba", "glegle-monster", "glegle-frog", "glegle-coffee"):
            self.assertIn(expected, packs)

        bm = packs["boymoder"]
        self.assertEqual(bm.sprite_size, 320)
        self.assertIn("coffee", bm.activities)
        frame, _ = bm.frame_for("work", 0.3)
        self.assertIsNotNone(frame)
        self.assertTrue((bm.poses_dir / frame).exists())

        surf, pad = bm.get_surface("idle.png", facing=1)
        self.assertIsNotNone(surf)
        self.assertGreaterEqual(pad, 0.0)
        self.assertLessEqual(pad, 0.35)

        flipped, _ = bm.get_surface("idle.png", facing=-1)
        self.assertIsNotNone(flipped)
        self.assertIsNot(surf, flipped)

        glegle = packs["glegle-boba"]
        walk_frame, bob = glegle.frame_for("walk", 0.1)
        self.assertEqual(walk_frame, "idle.png")
        self.assertGreater(bob, 0.0)

    def test_boymoder_quips_loaded_and_non_repeating(self):
        packs = discover_packs()
        bm = packs["boymoder"]
        expected_cats = (
            "idle", "working", "thinking", "attention", "celebrating", "error",
            "pet", "blush", "sit", "sleep", "drag", "land_hard", "coffee",
            "phone", "gaming", "music", "read", "chat", "dance", "stretch",
        )
        for cat in expected_cats:
            self.assertIn(cat, bm.quips)
            self.assertGreaterEqual(len(set(bm.quips[cat])), 100)

        actor = PetActor("main", bm, [MonitorRect(0, 0, 1280, 720)], Settings())
        seen = {actor._pick_quip("working") for _ in range(100)}
        self.assertEqual(len(seen), 100)

    def test_astolfo_pack_and_quips_loaded(self):
        packs = discover_packs()
        ast = packs["astolfo"]
        self.assertEqual(ast.sprite_size, 320)
        self.assertEqual(ast.role, "main")
        for act in ("coffee", "phone", "gaming", "music", "read", "chat", "dance", "stretch"):
            self.assertIn(act, ast.activities)
        for anim_name in ("idle", "walk", "run", "work", "thinking", "attention", "celebrate", "error", "fall", "climb", "ceiling", "sit"):
            frame, _ = ast.frame_for(anim_name, 0.2)
            self.assertIsNotNone(frame, f"astolfo missing {anim_name}")
            self.assertTrue((ast.poses_dir / frame).exists(), f"missing file {frame}")

        expected_cats = (
            "idle", "working", "thinking", "attention", "celebrating", "error",
            "pet", "blush", "sit", "sleep", "drag", "land_hard", "climb", "ceiling",
            "coffee", "phone", "gaming", "music", "read", "chat", "dance", "stretch",
        )
        for cat in expected_cats:
            self.assertIn(cat, ast.quips, f"astolfo missing quips.{cat}")
            lines = ast.quips[cat]
            self.assertGreaterEqual(len(set(lines)), 100, f"astolfo.{cat} < 100 unique lines")
            self.assertTrue(all(len(line) <= 38 for line in lines), f"astolfo.{cat} line too long")

        actor = PetActor("main", ast, [MonitorRect(0, 0, 1280, 720)], Settings(character="astolfo"))
        seen = {actor._pick_quip("idle") for _ in range(100)}
        self.assertEqual(len(seen), 100)

    def test_glegle_quips_loaded_and_concise(self):
        packs = discover_packs()
        expected_cats = (
            "idle", "working", "thinking", "attention", "celebrating", "error",
            "pet", "sleep", "drag", "land_hard", "climb", "ceiling", "sit",
        )
        for gid in ("glegle-coffee", "glegle-boba", "glegle-monster", "glegle-frog"):
            pack = packs[gid]
            for cat in expected_cats:
                self.assertIn(cat, pack.quips, f"{gid} missing {cat}")
                lines = pack.quips[cat]
                self.assertGreaterEqual(len(set(lines)), 60, f"{gid}.{cat} too few lines")
                self.assertTrue(all(len(line) <= 38 for line in lines), f"{gid}.{cat} line too long")


if __name__ == "__main__":
    unittest.main()
