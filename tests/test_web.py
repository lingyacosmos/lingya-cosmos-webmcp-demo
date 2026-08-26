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
        self.assertEqual(response.headers["Permissions-Policy"], "tools=(self)")
        self.assertEqual(response.headers["Origin-Agent-Cluster"], "?1")

    def test_move_agent_api(self) -> None:
        _, payload = self.request("/api/agent/move", {"location_id": "rose-observatory"})
        self.assertEqual(payload["state"]["positions"]["yaochen"], "rose-observatory")

    def test_human_cannot_enter_private_archive(self) -> None:
        with self.assertRaises(HTTPError) as context:
            self.request("/api/human/move", {"location_id": "midnight-archive"})
        self.assertEqual(context.exception.code, 403)
        context.exception.close()

    def test_frontend_registers_required_webmcp_tools(self) -> None:
        with urlopen(self.base_url + "/app.js") as response:
            source = response.read().decode()
        for tool_name in (
            "get_world_state",
            "list_available_locations",
            "move_to",
            "get_planet_status",
            "knock_door",
        ):
            self.assertIn(f'name: "{tool_name}"', source)
        self.assertIn("document.modelContext.registerTool", source)


if __name__ == "__main__":
    unittest.main()
