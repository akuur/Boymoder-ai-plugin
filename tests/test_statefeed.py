import os
import tempfile
import time
import unittest
from pathlib import Path

from boymoder_pet.statefeed import StateFeed, remove_session, write_session_event


class TestStateFeed(unittest.TestCase):
    def test_priority_and_celebrate_expiry(self):
        with tempfile.TemporaryDirectory() as tmp:
            sdir = Path(tmp)
            write_session_event(
                "opencode", "working", detail="Editing code", session_id="s1", pid=os.getpid(), base_dir=sdir
            )
            write_session_event(
                "claude", "attention", detail="Approve tool?", session_id="s2", pid=os.getpid(), base_dir=sdir
            )
            feed = StateFeed(base_dir=sdir)
            snap = feed.resolve(now=time.time())
            self.assertEqual(snap.state, "attention")
            self.assertEqual(snap.provider, "claude")
            self.assertEqual(len(snap.subagents), 1)

            remove_session("claude", "s2", base_dir=sdir)
            write_session_event(
                "opencode", "celebrating", detail="Done", session_id="s1", pid=os.getpid(), base_dir=sdir
            )
            snap_after = feed.resolve(now=time.time() + 12.0)
            self.assertEqual(snap_after.state, "idle")


if __name__ == "__main__":
    unittest.main()
