import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

from boymoder_pet.watchers import AntigravityWatcher


class TestWatchers(unittest.TestCase):
    def test_antigravity_watcher_parent_subagents_and_celebrate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db = root / "conversation_summaries.db"
            state_pb = root / "antigravity_state.pbtxt"
            state_pb.write_text("last_selected_agent_model: MODEL_TEST_4\n", encoding="utf-8")

            now = time.time()
            conn = sqlite3.connect(db)
            conn.execute(
                """
                CREATE TABLE conversation_summaries (
                    conversation_id TEXT PRIMARY KEY,
                    title TEXT,
                    status TEXT,
                    not_fully_idle INTEGER,
                    killed INTEGER,
                    last_modified_time REAL,
                    parent_conversation_id TEXT
                )
                """
            )
            conn.execute(
                "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("c1", "Build feature", "CASCADE_RUN_STATUS_RUNNING", 1, 0, now, ""),
            )
            conn.execute(
                "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?, ?)",
                ("c2", "Research docs", "CASCADE_RUN_STATUS_RUNNING", 1, 0, now, "c1"),
            )
            conn.commit()
            conn.close()

            watcher = AntigravityWatcher(db_path=db, state_path=state_pb)
            sessions = watcher.poll(now=now)
            self.assertEqual(len(sessions), 1)
            self.assertEqual(sessions[0].state, "working")
            self.assertEqual(sessions[0].model, "MODEL_TEST_4")
            self.assertEqual(len(sessions[0].subagents), 1)
            self.assertEqual(sessions[0].subagents[0]["role"], "Research docs")

            # Transition to idle -> emits temporary celebrating session
            conn = sqlite3.connect(db)
            conn.execute(
                "UPDATE conversation_summaries SET status='CASCADE_RUN_STATUS_IDLE', not_fully_idle=0"
            )
            conn.commit()
            conn.close()

            done_sessions = watcher.poll(now=now + 1.0)
            self.assertEqual(len(done_sessions), 1)
            self.assertEqual(done_sessions[0].state, "celebrating")


if __name__ == "__main__":
    unittest.main()
