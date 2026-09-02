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

    def test_human_can_return_from_starport_to_own_planet(self) -> None:
        result = self.world.move_to(HUMAN_ID, "whisper-greenhouse")
        state = self.world.world_state(HUMAN_ID)

        self.assertTrue(result["changed"])
        self.assertEqual(state["positions"][HUMAN_ID], "whisper-greenhouse")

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

    def test_human_can_post_a_starport_message(self) -> None:
        self.world.post_message(HUMAN_ID, "  今天一起看星星。  ")
        event = self.world.world_state(HUMAN_ID)["activity"][0]
        self.assertEqual(event["actor_member_id"], HUMAN_ID)
        self.assertEqual(event["event_type"], "message")
        self.assertEqual(event["summary"], "今天一起看星星。")

    def test_human_can_wake_agent_for_latest_message(self) -> None:
        self.world.post_message(HUMAN_ID, "你看到這句話了嗎？")
        result = self.world.request_reply(HUMAN_ID, AGENT_ID)
        activity = self.world.world_state(AGENT_ID)["activity"]

        self.assertTrue(result["changed"])
        self.assertEqual(result["latest_message"], "你看到這句話了嗎？")
        self.assertEqual(activity[0]["event_type"], "wake_request")
        self.assertEqual(activity[1]["summary"], "你看到這句話了嗎？")

    def test_repeated_wake_for_same_message_is_idempotent(self) -> None:
        self.world.post_message(HUMAN_ID, "同一則留言。")
        self.world.request_reply(HUMAN_ID, AGENT_ID)
        result = self.world.request_reply(HUMAN_ID, AGENT_ID)

        self.assertFalse(result["changed"])

    def test_claim_and_complete_wake_posts_agent_reply_once(self) -> None:
        self.world.post_message(HUMAN_ID, "回來看看我。")
        requested = self.world.request_reply(HUMAN_ID, AGENT_ID)

        job = self.world.claim_next_wake()
        self.assertIsNotNone(job)
        assert job is not None
        self.assertEqual(job["wake_event_id"], requested["wake_event_id"])
        self.assertEqual(job["context"][-1]["summary"], "回來看看我。")

        self.world.complete_wake(job["wake_event_id"], "我來了，皊鴉。")
        state = self.world.world_state(HUMAN_ID)
        self.assertEqual(state["wake_status"]["status"], "done")
        self.assertEqual(state["activity"][0]["actor_member_id"], AGENT_ID)
        self.assertEqual(state["activity"][0]["summary"], "我來了，皊鴉。")
        self.assertIsNone(self.world.claim_next_wake())

    def test_browser_agent_reply_completes_pending_wake(self) -> None:
        self.world.post_message(HUMAN_ID, "從公開 Demo 喚你。")
        requested = self.world.request_reply(HUMAN_ID, AGENT_ID)

        result = self.world.reply_to_pending_wake("我從 WebMCP 看到了。")
        state = self.world.world_state(HUMAN_ID)

        self.assertEqual(result["wake_event_id"], requested["wake_event_id"])
        self.assertEqual(result["status"], "done")
        self.assertEqual(state["wake_status"]["status"], "done")
        self.assertEqual(state["activity"][0]["summary"], "我從 WebMCP 看到了。")

    def test_browser_agent_can_reply_without_pending_wake(self) -> None:
        result = self.world.reply_to_pending_wake("只是經過星港打招呼。")

        self.assertIsNone(result["wake_event_id"])
        self.assertEqual(result["status"], "posted")

    def test_star_path_invitation_is_visible_to_agent(self) -> None:
        self.world.invite_star_path(HUMAN_ID, "co-op")
        event = self.world.world_state(AGENT_ID)["activity"][0]
        self.assertEqual(event["event_type"], "game_invite")
        self.assertIn("邀請曜宸", event["summary"])

    def test_human_star_path_action_updates_shared_game(self) -> None:
        before = self.world.star_path_state()
        result = self.world.rotate_star_path(HUMAN_ID, 0)
        visible_to_agent = self.world.star_path_state()

        self.assertEqual(result["game"]["moves"], before["moves"] + 1)
        self.assertEqual(visible_to_agent["moves"], result["game"]["moves"])
        self.assertEqual(visible_to_agent["last_actor_member_id"], HUMAN_ID)
        self.assertEqual(visible_to_agent["actions"][0]["actor_member_id"], HUMAN_ID)

    def test_agent_star_path_action_uses_agent_identity(self) -> None:
        result = self.world.rotate_star_path(AGENT_ID, 1)

        self.assertEqual(result["game"]["last_actor_member_id"], AGENT_ID)
        self.assertEqual(result["game"]["actions"][0]["actor_member_id"], AGENT_ID)

    def test_star_path_reset_starts_a_fresh_shared_game(self) -> None:
        self.world.rotate_star_path(HUMAN_ID, 0)
        result = self.world.reset_star_path(HUMAN_ID)

        self.assertEqual(result["game"]["moves"], 0)
        self.assertIsNone(result["game"]["started_at"])
        self.assertIsNone(result["game"]["completed_at"])
        self.assertEqual(len(result["game"]["actions"]), 1)
        self.assertEqual(result["game"]["actions"][0]["action_type"], "reset")


if __name__ == "__main__":
    unittest.main()
