from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from cosmos_demo.world import AGENT_ID, HUMAN_ID, PermissionDenied, WorldService


class WorldServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.world = WorldService(Path(self.temp_dir.name) / "world.db")

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_agent_can_discover_own_private_archive(self) -> None:
        ids = {item["location_id"] for item in self.world.list_available_locations(AGENT_ID)}
        self.assertIn("midnight-archive", ids)

    def test_human_cannot_discover_or_enter_agent_private_archive(self) -> None:
        ids = {item["location_id"] for item in self.world.list_available_locations(HUMAN_ID)}
        self.assertNotIn("midnight-archive", ids)
        with self.assertRaises(PermissionDenied):
            self.world.move_to(HUMAN_ID, "midnight-archive")

    def test_agent_move_updates_shared_world(self) -> None:
        result = self.world.move_to(AGENT_ID, "rose-observatory")
        state = self.world.world_state(HUMAN_ID)
        self.assertTrue(result["changed"])
        self.assertEqual(state["positions"][AGENT_ID], "rose-observatory")
        self.assertEqual(state["activity"][0]["event_type"], "move")

    def test_repeated_move_is_idempotent(self) -> None:
        self.world.move_to(AGENT_ID, "rose-observatory")
        revision = self.world.world_state(HUMAN_ID)["revision"]
        result = self.world.move_to(AGENT_ID, "rose-observatory")
        self.assertFalse(result["changed"])
        self.assertEqual(self.world.world_state(HUMAN_ID)["revision"], revision)

    def test_status_hides_inaccessible_current_location(self) -> None:
        self.world.move_to(AGENT_ID, "midnight-archive")
        status = self.world.get_planet_status(HUMAN_ID, AGENT_ID)
        self.assertIsNone(status["current_location"])

    def test_knock_creates_visible_activity(self) -> None:
        result = self.world.knock_door(HUMAN_ID, AGENT_ID)
        self.assertEqual(result["status"], "pending")
        self.assertEqual(self.world.world_state(HUMAN_ID)["activity"][0]["event_type"], "knock")


if __name__ == "__main__":
    unittest.main()

