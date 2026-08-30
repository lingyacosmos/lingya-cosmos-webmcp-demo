from __future__ import annotations

import argparse
import json
import mimetypes
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

from .world import AGENT_ID, HUMAN_ID, PermissionDenied, WorldError, WorldService
from .wake_worker import WakeWorker, WakeWorkerConfig


PROJECT_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = PROJECT_DIR / "static"
DEFAULT_DB_PATH = PROJECT_DIR / "var" / "webmcp-demo.db"


class DemoApp:
    def __init__(
        self,
        world: WorldService,
        wake_notifier: Callable[[], None] | None = None,
        *,
        local_wake_enabled: bool = False,
    ) -> None:
        self.world = world
        self.wake_notifier = wake_notifier
        self.local_wake_enabled = local_wake_enabled

    def state(self) -> dict[str, Any]:
        state = self.world.world_state(HUMAN_ID)
        state["wake_mode"] = "local_worker" if self.local_wake_enabled else "webmcp_browser"
        return state

    def agent_locations(self) -> list[dict[str, Any]]:
        return self.world.list_available_locations(AGENT_ID)

    def move_agent(self, location_id: str) -> dict[str, Any]:
        result = self.world.move_to(AGENT_ID, location_id)
        return {"result": result, "state": self.state()}

    def move_human(self, location_id: str) -> dict[str, Any]:
        result = self.world.move_to(HUMAN_ID, location_id)
        return {"result": result, "state": self.state()}

    def planet_status(self, member_id: str) -> dict[str, Any]:
        return self.world.get_planet_status(HUMAN_ID, member_id)

    def knock(self, owner_id: str) -> dict[str, Any]:
        result = self.world.knock_door(HUMAN_ID, owner_id)
        return {"result": result, "state": self.state()}

    def post_human_message(self, text: str) -> dict[str, Any]:
        result = self.world.post_message(HUMAN_ID, text)
        return {"result": result, "state": self.state()}

    def wake_agent(self, text: str = "") -> dict[str, Any]:
        if text.strip():
            self.world.post_message(HUMAN_ID, text)
        result = self.world.request_reply(HUMAN_ID, AGENT_ID)
        if result["changed"] and self.wake_notifier is not None:
            self.wake_notifier()
        return {"result": result, "state": self.state()}

    def post_agent_message(self, text: str) -> dict[str, Any]:
        result = self.world.reply_to_pending_wake(text)
        return {"result": result, "state": self.state()}

    def invite_star_path(self, mode: str) -> dict[str, Any]:
        result = self.world.invite_star_path(HUMAN_ID, mode)
        return {"result": result, "state": self.state()}

    def star_path(self) -> dict[str, Any]:
        return self.world.star_path_state()

    def rotate_star_path(self, actor_id: str, tile_index: int) -> dict[str, Any]:
        return self.world.rotate_star_path(actor_id, tile_index)

    def reset_star_path(self) -> dict[str, Any]:
        return self.world.reset_star_path(HUMAN_ID)

    def reset(self) -> dict[str, Any]:
        self.world.reset_demo()
        return {"state": self.state()}


def make_handler(app: DemoApp) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "LingYACosmosWebMCP/0.1"

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path == "/api/state":
                self._json(app.state())
                return
            if parsed.path == "/api/health":
                self._json({"status": "ok"})
                return
            if parsed.path == "/api/agent/locations":
                self._json({"locations": app.agent_locations()})
                return
            if parsed.path == "/api/planet-status":
                member_id = parse_qs(parsed.query).get("member_id", [AGENT_ID])[0]
                self._handle(lambda: app.planet_status(member_id))
                return
            if parsed.path == "/api/star-path":
                self._handle(app.star_path)
                return
            self._static(parsed.path)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            routes = {
                "/api/agent/move": lambda body: app.move_agent(str(body.get("location_id", ""))),
                "/api/human/move": lambda body: app.move_human(str(body.get("location_id", ""))),
                "/api/knock": lambda body: app.knock(str(body.get("owner_id", AGENT_ID))),
                "/api/human/message": lambda body: app.post_human_message(str(body.get("text", ""))),
                "/api/wake": lambda body: app.wake_agent(str(body.get("text", ""))),
                "/api/agent/message": lambda body: app.post_agent_message(str(body.get("text", ""))),
                "/api/star-path/invite": lambda body: app.invite_star_path(str(body.get("mode", ""))),
                "/api/star-path/human/rotate": lambda body: app.rotate_star_path(
                    HUMAN_ID, int(body.get("tile_index", -1))
                ),
                "/api/star-path/agent/rotate": lambda body: app.rotate_star_path(
                    AGENT_ID, int(body.get("tile_index", -1))
                ),
                "/api/star-path/reset": lambda body: app.reset_star_path(),
                "/api/reset": lambda body: app.reset(),
            }
            action = routes.get(parsed.path)
            if action is None:
                self._json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
                return
            self._handle(lambda: action(self._read_json()))

        def _handle(self, action: Any) -> None:
            try:
                self._json(action())
            except PermissionDenied as exc:
                self._json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            except (WorldError, TypeError, ValueError) as exc:
                self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 16_384:
                raise ValueError("Request body is too large.")
            raw = self.rfile.read(length)
            if not raw:
                return {}
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("JSON body must be an object.")
            return payload

        def _static(self, request_path: str) -> None:
            relative = "index.html" if request_path in {"", "/"} else request_path.lstrip("/")
            target = (STATIC_DIR / relative).resolve()
            if STATIC_DIR.resolve() not in target.parents and target != STATIC_DIR.resolve():
                self._json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
                return
            if not target.is_file():
                self._json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
                return
            content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            data = target.read_bytes()
            self.send_response(HTTPStatus.OK)
            self._security_headers()
            self.send_header("Content-Type", f"{content_type}; charset=utf-8" if content_type.startswith("text/") else content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _json(self, payload: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self._security_headers()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _security_headers(self) -> None:
            self.send_header("Origin-Agent-Cluster", "?1")
            self.send_header("Permissions-Policy", "tools=(self)")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")

        def log_message(self, format: str, *args: Any) -> None:
            if os.environ.get("COSMOS_DEMO_QUIET") != "1":
                super().log_message(format, *args)

    return Handler


def create_server(
    db_path: Path | str = DEFAULT_DB_PATH,
    host: str = "127.0.0.1",
    port: int = 8770,
    app: DemoApp | None = None,
) -> ThreadingHTTPServer:
    demo_app = app or DemoApp(WorldService(db_path))
    return ThreadingHTTPServer((host, port), make_handler(demo_app))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the LingYA Cosmos WebMCP demo.")
    default_host = "0.0.0.0" if os.environ.get("RENDER") else "127.0.0.1"
    parser.add_argument("--host", default=os.environ.get("HOST", default_host))
    parser.add_argument("--port", default=int(os.environ.get("PORT", "8770")), type=int)
    parser.add_argument("--db", default=os.environ.get("COSMOS_DB_PATH", str(DEFAULT_DB_PATH)))
    args = parser.parse_args()
    world = WorldService(args.db)
    wake_worker = WakeWorker(world, WakeWorkerConfig.from_env(PROJECT_DIR))
    app = DemoApp(
        world,
        wake_notifier=wake_worker.notify,
        local_wake_enabled=wake_worker.enabled,
    )
    server = create_server(args.db, args.host, args.port, app=app)
    wake_worker.start()
    wake_label = "on" if wake_worker.enabled else "off"
    print(f"LingYA Cosmos WebMCP demo: http://{args.host}:{args.port} (auto wake: {wake_label})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        wake_worker.stop()
        server.server_close()


if __name__ == "__main__":
    main()
