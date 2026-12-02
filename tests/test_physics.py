import random
import unittest

from boymoder_pet.physics import MonitorRect, Move, WanderEngine


class TestPhysics(unittest.TestCase):
    def test_throw_hits_wall_bounces_and_falls(self):
        mon = MonitorRect(0, 0, 1000, 800, "DP-1")
        eng = WanderEngine([mon], pet_size=100, mode="active", rng=random.Random(42))
        eng.x = 120.0
        eng.y = 400.0
        eng.begin_drag()
        eng.end_drag(-15.0, -4.0)
        self.assertEqual(eng.move_state, Move.THROW)

        bounced = False
        landed = False
        for _ in range(120):
            eng.step()
            self.assertNotEqual(eng.move_state, Move.CLIMB_LEFT)
            if eng.x == eng.x_min and eng._vx > 0:
                bounced = True
            if eng.y == eng.y_max and eng.move_state in (Move.LAND_SOFT, Move.LAND_HARD, Move.SIT):
                landed = True
                break
        self.assertTrue(bounced)
        self.assertTrue(landed)

    def test_throw_hits_ceiling_and_falls(self):
        mon = MonitorRect(0, 0, 1000, 800, "DP-1")
        eng = WanderEngine([mon], pet_size=100, mode="calm")
        eng.x = 400.0
        eng.y = 30.0
        eng.begin_drag()
        eng.end_drag(0.0, -14.0)
        self.assertEqual(eng.move_state, Move.THROW)

        for _ in range(15):
            eng.step()
            self.assertNotEqual(eng.move_state, Move.CEILING)
        self.assertGreater(eng._vy, 0.0)

    def test_multi_monitor_drag_transfer(self):
        m1 = MonitorRect(0, 0, 1920, 1080, "DP-1")
        m2 = MonitorRect(1920, 0, 1920, 1080, "DP-2")
        eng = WanderEngine([m1, m2], pet_size=120)
        eng.drag_to(2500.0, 500.0)
        self.assertEqual(eng.active_monitor.name, "DP-2")

    def test_slow_release_does_not_throw(self):
        mon = MonitorRect(0, 0, 1000, 800, "DP-1")
        eng = WanderEngine([mon], pet_size=100, mode="calm")
        eng.x = 300.0
        eng.y = 400.0
        eng.begin_drag()
        eng.end_drag(2.5, -1.0)
        self.assertEqual(eng.move_state, Move.FALL)

    def test_climbing_faces_the_wall(self):
        mon = MonitorRect(0, 0, 1000, 800, "DP-1")
        eng = WanderEngine([mon], pet_size=100)
        eng.y = 400.0
        eng.move_state = Move.CLIMB_LEFT
        eng.step()
        self.assertEqual(eng.direction, -1)

        eng.move_state = Move.CLIMB_RIGHT
        eng.step()
        self.assertEqual(eng.direction, 1)

    def test_agent_busy_wakes_nap(self):
        mon = MonitorRect(0, 0, 800, 600, "eDP-1")
        eng = WanderEngine([mon], pet_size=100)
        eng.force_nap()
        self.assertEqual(eng.move_state, Move.SLEEP)
        eng.step(agent_busy=True)
        self.assertEqual(eng.move_state, Move.SIT)


if __name__ == "__main__":
    unittest.main()
