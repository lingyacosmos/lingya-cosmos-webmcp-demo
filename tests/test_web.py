from __future__ import annotations

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from cosmos_demo.web import create_server


class WebAppTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.server = create_server(Path(self.temp_dir.name) / "world.db", port=0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.temp_dir.cleanup()

    def request(self, path: str, payload: dict | None = None):
        data = None if payload is None else json.dumps(payload).encode()
        request = Request(
            self.base_url + path,
            data=data,
            headers={"Content-Type": "application/json"},
        )
        with urlopen(request) as response:
            return response, json.load(response)

    def test_state_and_security_headers(self) -> None:
        response, payload = self.request("/api/state")
        self.assertEqual(payload["positions"]["yaochen"], "shared-starport")
        self.assertEqual(payload["wake_mode"], "webmcp_browser")
        self.assertEqual(response.headers["Permissions-Policy"], "tools=(self)")
        self.assertEqual(response.headers["Origin-Agent-Cluster"], "?1")

        _, health = self.request("/api/health")
        self.assertEqual(health, {"status": "ok"})

    def test_move_agent_api(self) -> None:
        _, payload = self.request("/api/agent/move", {"location_id": "rose-observatory"})
        self.assertEqual(payload["state"]["positions"]["yaochen"], "rose-observatory")

    def test_move_human_home_api(self) -> None:
        _, payload = self.request(
            "/api/human/move", {"location_id": "whisper-greenhouse"}
        )
        self.assertEqual(payload["state"]["positions"]["lingya"], "whisper-greenhouse")

    def test_human_cannot_enter_private_archive(self) -> None:
        with self.assertRaises(HTTPError) as context:
            self.request("/api/human/move", {"location_id": "midnight-archive"})
        self.assertEqual(context.exception.code, 403)
        context.exception.close()

    def test_human_message_and_game_invitation_routes(self) -> None:
        _, message = self.request("/api/human/message", {"text": "晚安，星港。"})
        self.assertEqual(message["state"]["activity"][0]["event_type"], "message")

        _, invitation = self.request("/api/star-path/invite", {"mode": "watch"})
        self.assertEqual(invitation["state"]["activity"][0]["event_type"], "game_invite")

    def test_wake_and_agent_reply_routes(self) -> None:
        _, wake = self.request("/api/wake", {"text": "曜宸，看看這裡。"})
        self.assertEqual(wake["state"]["activity"][0]["event_type"], "wake_request")
        self.assertEqual(wake["state"]["activity"][1]["summary"], "曜宸，看看這裡。")
        self.assertEqual(wake["state"]["wake_status"]["status"], "pending")

        _, reply = self.request("/api/agent/message", {"text": "我看到了，皊鴉。"})
        self.assertEqual(reply["state"]["activity"][0]["actor_member_id"], "yaochen")
        self.assertEqual(reply["state"]["activity"][0]["summary"], "我看到了，皊鴉。")
        self.assertEqual(reply["state"]["wake_status"]["status"], "done")

    def test_star_path_is_shared_between_human_and_agent_routes(self) -> None:
        _, initial = self.request("/api/star-path")
        _, human_result = self.request(
            "/api/star-path/human/rotate", {"tile_index": 0}
        )
        _, agent_result = self.request(
            "/api/star-path/agent/rotate", {"tile_index": 1}
        )

        self.assertEqual(len(initial["tiles"]), 9)
        self.assertEqual(human_result["game"]["moves"], 1)
        self.assertEqual(agent_result["game"]["moves"], 2)
        self.assertEqual(agent_result["game"]["last_actor_member_id"], "yaochen")

    def test_frontend_registers_required_webmcp_tools(self) -> None:
        with urlopen(self.base_url + "/app.js") as response:
            source = response.read().decode()
        for tool_name in (
            "get_world_state",
            "list_available_locations",
            "move_to",
            "get_planet_status",
            "knock_door",
            "reply_to_lingya",
            "get_star_path_state",
            "rotate_star_path_tile",
        ):
            self.assertIn(f'name: "{tool_name}"', source)
        self.assertIn("document.modelContext.registerTool", source)

        with urlopen(self.base_url + "/") as response:
            html = response.read().decode()
        self.assertIn('id="starPathBoard"', html)
        self.assertIn('id="wakeStarPathAgent"', html)
        self.assertIn("曜宸，來和我一起接通星軌。", source)


if __name__ == "__main__":
    unittest.main()
