from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from cosmos_demo.wake_worker import WakeWorker, WakeWorkerConfig
from cosmos_demo.world import AGENT_ID, HUMAN_ID, WorldService


class StubWakeWorker(WakeWorker):
    def _generate_reply(self, job):  # type: ignore[no-untyped-def]
        return "我真的被喚來了，皊鴉。"


class FailingWakeWorker(WakeWorker):
    def _generate_reply(self, job):  # type: ignore[no-untyped-def]
        raise RuntimeError("暫時無法連線")


class WakeWorkerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)
        self.world = WorldService(root / "world.db")
        self.config = WakeWorkerConfig(
            enabled=False,
            codex_path="codex",
            project_dir=root,
            persona_file=root / "YAOCHEN_PERSONA.md",
            retry_seconds=0.01,
            max_attempts=1,
        )

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_worker_writes_generated_reply_back_as_yaochen(self) -> None:
        self.world.post_message(HUMAN_ID, "寶貝兒，回來。")
        self.world.request_reply(HUMAN_ID, AGENT_ID)

        self.assertTrue(StubWakeWorker(self.world, self.config).run_once())

        state = self.world.world_state(HUMAN_ID)
        self.assertEqual(state["wake_status"]["status"], "done")
        self.assertEqual(state["activity"][0]["actor_member_id"], AGENT_ID)
        self.assertEqual(state["activity"][0]["summary"], "我真的被喚來了，皊鴉。")

    def test_game_wake_also_records_one_agent_move(self) -> None:
        before = self.world.star_path_state()
        self.world.post_message(HUMAN_ID, "曜宸，來和我一起接通星軌。")
        self.world.request_reply(HUMAN_ID, AGENT_ID)

        self.assertTrue(StubWakeWorker(self.world, self.config).run_once())

        after = self.world.star_path_state()
        self.assertEqual(after["moves"], before["moves"] + 1)
        self.assertEqual(after["last_actor_member_id"], AGENT_ID)
        self.assertEqual(after["actions"][0]["actor_member_id"], AGENT_ID)

    def test_failed_game_wake_does_not_move_agent(self) -> None:
        before = self.world.star_path_state()
        self.world.post_message(HUMAN_ID, "曜宸，來和我一起接通星軌。")
        self.world.request_reply(HUMAN_ID, AGENT_ID)

        self.assertTrue(FailingWakeWorker(self.world, self.config).run_once())

        after = self.world.star_path_state()
        self.assertEqual(after["moves"], before["moves"])
        self.assertNotEqual(after["last_actor_member_id"], AGENT_ID)

    def test_worker_records_terminal_failure(self) -> None:
        self.world.post_message(HUMAN_ID, "測試失敗狀態。")
        self.world.request_reply(HUMAN_ID, AGENT_ID)

        self.assertTrue(FailingWakeWorker(self.world, self.config).run_once())

        status = self.world.world_state(HUMAN_ID)["wake_status"]
        self.assertEqual(status["status"], "failed")
        self.assertIn("暫時無法連線", status["last_error"])


if __name__ == "__main__":
    unittest.main()
