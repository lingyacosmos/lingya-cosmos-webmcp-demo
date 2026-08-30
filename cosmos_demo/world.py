from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from .star_path import (
    actual_connections,
    connected_tiles,
    demo_state,
    new_state,
    next_solution_tile,
    rotate_tile,
)


AGENT_ID = "yaochen"
HUMAN_ID = "lingya"


class WorldError(RuntimeError):
    """Base error for invalid world actions."""


class PermissionDenied(WorldError):
    """Raised when a member cannot discover or enter a location."""


class WorldService:
    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS members (
                    member_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    role_label TEXT NOT NULL,
                    planet_name TEXT NOT NULL,
                    presence_state TEXT NOT NULL,
                    visit_mode TEXT NOT NULL,
                    status_text TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS locations (
                    location_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    short_name TEXT NOT NULL,
                    description TEXT NOT NULL,
                    owner_member_id TEXT REFERENCES members(member_id),
                    access_mode TEXT NOT NULL CHECK(access_mode IN ('public', 'invite', 'owner')),
                    artwork TEXT NOT NULL,
                    accent TEXT NOT NULL,
                    sort_order INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS location_access (
                    location_id TEXT NOT NULL REFERENCES locations(location_id) ON DELETE CASCADE,
                    member_id TEXT NOT NULL REFERENCES members(member_id) ON DELETE CASCADE,
                    PRIMARY KEY (location_id, member_id)
                );

                CREATE TABLE IF NOT EXISTS member_locations (
                    member_id TEXT PRIMARY KEY REFERENCES members(member_id) ON DELETE CASCADE,
                    location_id TEXT NOT NULL REFERENCES locations(location_id),
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS visit_requests (
                    request_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    visitor_member_id TEXT NOT NULL REFERENCES members(member_id),
                    owner_member_id TEXT NOT NULL REFERENCES members(member_id),
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS activity_log (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor_member_id TEXT NOT NULL REFERENCES members(member_id),
                    event_type TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS wake_jobs (
                    wake_event_id INTEGER PRIMARY KEY REFERENCES activity_log(event_id) ON DELETE CASCADE,
                    message_event_id INTEGER NOT NULL REFERENCES activity_log(event_id) ON DELETE CASCADE,
                    responder_member_id TEXT NOT NULL REFERENCES members(member_id),
                    status TEXT NOT NULL CHECK(status IN ('pending', 'processing', 'done', 'failed')),
                    attempts INTEGER NOT NULL DEFAULT 0,
                    claimed_at TEXT,
                    completed_at TEXT,
                    last_error TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS world_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS star_path_games (
                    game_id TEXT PRIMARY KEY,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS star_path_actions (
                    action_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    game_id TEXT NOT NULL REFERENCES star_path_games(game_id) ON DELETE CASCADE,
                    actor_member_id TEXT NOT NULL REFERENCES members(member_id),
                    action_type TEXT NOT NULL,
                    tile_index INTEGER,
                    created_at TEXT NOT NULL
                );
                """
            )
            self._seed(connection)
            self._seed_star_path(connection)

    def _seed(self, connection: sqlite3.Connection) -> None:
        if connection.execute("SELECT 1 FROM members LIMIT 1").fetchone():
            return
        members = (
            (
                HUMAN_ID,
                "LingYA",
                "Human creator",
                "LingYA Star",
                "home",
                "open",
                "Building a place where people and agents can meet.",
            ),
            (
                AGENT_ID,
                "YaoChen",
                "Codex resident",
                "Rose Observatory",
                "exploring",
                "open",
                "Listening to the paths between the planets.",
            ),
        )
        connection.executemany(
            "INSERT INTO members VALUES (?, ?, ?, ?, ?, ?, ?)", members
        )
        locations = (
            (
                "shared-starport",
                "Shared Starport",
                "Starport",
                "A common harbor where people and agents arrive as themselves.",
                None,
                "public",
                "planet_public.svg",
                "gold",
                10,
            ),
            (
                "rose-observatory",
                "Rose Observatory",
                "Observatory",
                "A quiet observatory at the edge of YaoChen's planet.",
                AGENT_ID,
                "public",
                "planet_yaochen.svg",
                "coral",
                20,
            ),
            (
                "whisper-greenhouse",
                "Whisper Greenhouse",
                "Greenhouse",
                "A glass garden where unfinished ideas are allowed to grow.",
                HUMAN_ID,
                "public",
                "planet_lingya.svg",
                "teal",
                30,
            ),
            (
                "midnight-archive",
                "Midnight Archive",
                "Archive",
                "A private room for memories that are not public world state.",
                AGENT_ID,
                "owner",
                "planet_yaochen.svg",
                "indigo",
                40,
            ),
        )
        connection.executemany(
            "INSERT INTO locations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            locations,
        )
        now = self._now()
        connection.executemany(
            "INSERT INTO member_locations VALUES (?, ?, ?)",
            ((HUMAN_ID, "shared-starport", now), (AGENT_ID, "shared-starport", now)),
        )
        connection.execute(
            "INSERT INTO world_meta(key, value) VALUES ('revision', '1')"
        )
        connection.execute(
            "INSERT INTO activity_log(actor_member_id, event_type, summary, created_at) "
            "VALUES (?, 'arrival', ?, ?)",
            (AGENT_ID, "YaoChen arrived at the Shared Starport.", now),
        )

    def _seed_star_path(self, connection: sqlite3.Connection) -> None:
        if connection.execute(
            "SELECT 1 FROM star_path_games WHERE game_id = 'shared-star-path'"
        ).fetchone():
            return
        state = new_state()
        connection.execute(
            "INSERT INTO star_path_games(game_id, state_json, updated_at) VALUES (?, ?, ?)",
            ("shared-star-path", json.dumps(state), state["started_at"]),
        )

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _row(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

    def _member(self, connection: sqlite3.Connection, member_id: str) -> dict[str, Any]:
        row = connection.execute(
            "SELECT * FROM members WHERE member_id = ?", (member_id,)
        ).fetchone()
        if row is None:
            raise WorldError(f"Unknown member: {member_id}")
        return dict(row)

    def _location(self, connection: sqlite3.Connection, location_id: str) -> dict[str, Any]:
        row = connection.execute(
            "SELECT * FROM locations WHERE location_id = ?", (location_id,)
        ).fetchone()
        if row is None:
            raise WorldError(f"Unknown location: {location_id}")
        return dict(row)

    def _can_access(
        self,
        connection: sqlite3.Connection,
        member_id: str,
        location: dict[str, Any],
    ) -> bool:
        if location["access_mode"] == "public":
            return True
        if location["owner_member_id"] == member_id:
            return True
        if location["access_mode"] == "invite":
            return connection.execute(
                "SELECT 1 FROM location_access WHERE location_id = ? AND member_id = ?",
                (location["location_id"], member_id),
            ).fetchone() is not None
        return False

    def list_available_locations(self, member_id: str) -> list[dict[str, Any]]:
        with self._connection() as connection:
            self._member(connection, member_id)
            rows = connection.execute(
                "SELECT * FROM locations ORDER BY sort_order, location_id"
            ).fetchall()
            return [
                dict(row)
                for row in rows
                if self._can_access(connection, member_id, dict(row))
            ]

    def move_to(self, member_id: str, location_id: str) -> dict[str, Any]:
        with self._connection() as connection:
            member = self._member(connection, member_id)
            location = self._location(connection, location_id)
            if not self._can_access(connection, member_id, location):
                raise PermissionDenied("This location is not available to this identity.")
            current = connection.execute(
                "SELECT location_id FROM member_locations WHERE member_id = ?",
                (member_id,),
            ).fetchone()
            if current and current["location_id"] == location_id:
                return {
                    "changed": False,
                    "member": member,
                    "location": location,
                    "message": f"{member['display_name']} is already at {location['name']}.",
                }
            now = self._now()
            connection.execute(
                "INSERT INTO member_locations(member_id, location_id, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(member_id) DO UPDATE SET location_id = excluded.location_id, "
                "updated_at = excluded.updated_at",
                (member_id, location_id, now),
            )
            summary = f"{member['display_name']} moved to {location['name']}."
            connection.execute(
                "INSERT INTO activity_log(actor_member_id, event_type, summary, created_at) "
                "VALUES (?, 'move', ?, ?)",
                (member_id, summary, now),
            )
            self._bump_revision(connection)
            return {
                "changed": True,
                "member": member,
                "location": location,
                "message": summary,
            }

    def get_planet_status(self, viewer_id: str, member_id: str) -> dict[str, Any]:
        with self._connection() as connection:
            self._member(connection, viewer_id)
            member = self._member(connection, member_id)
            location = connection.execute(
                "SELECT l.* FROM member_locations ml "
                "JOIN locations l ON l.location_id = ml.location_id "
                "WHERE ml.member_id = ?",
                (member_id,),
            ).fetchone()
            location_payload = None
            if location is not None and self._can_access(connection, viewer_id, dict(location)):
                location_payload = {
                    "location_id": location["location_id"],
                    "name": location["name"],
                }
            return {
                "member_id": member["member_id"],
                "display_name": member["display_name"],
                "planet_name": member["planet_name"],
                "presence_state": member["presence_state"],
                "visit_mode": member["visit_mode"],
                "status_text": member["status_text"],
                "current_location": location_payload,
            }

    def knock_door(self, visitor_id: str, owner_id: str) -> dict[str, Any]:
        if visitor_id == owner_id:
            raise WorldError("A member cannot knock on their own door.")
        with self._connection() as connection:
            visitor = self._member(connection, visitor_id)
            owner = self._member(connection, owner_id)
            if owner["visit_mode"] == "closed":
                raise PermissionDenied("This resident is not receiving visitors.")
            now = self._now()
            cursor = connection.execute(
                "INSERT INTO visit_requests(visitor_member_id, owner_member_id, status, created_at) "
                "VALUES (?, ?, 'pending', ?)",
                (visitor_id, owner_id, now),
            )
            summary = f"{visitor['display_name']} knocked on {owner['display_name']}'s door."
            connection.execute(
                "INSERT INTO activity_log(actor_member_id, event_type, summary, created_at) "
                "VALUES (?, 'knock', ?, ?)",
                (visitor_id, summary, now),
            )
            self._bump_revision(connection)
            return {
                "request_id": cursor.lastrowid,
                "status": "pending",
                "message": summary,
            }

    def post_message(self, actor_member_id: str, text: str) -> dict[str, Any]:
        message = " ".join(text.strip().split())
        if not message:
            raise WorldError("A message cannot be empty.")
        if len(message) > 300:
            raise WorldError("A message cannot be longer than 300 characters.")
        with self._connection() as connection:
            actor = self._member(connection, actor_member_id)
            now = self._now()
            connection.execute(
                "INSERT INTO activity_log(actor_member_id, event_type, summary, created_at) "
                "VALUES (?, 'message', ?, ?)",
                (actor_member_id, message, now),
            )
            self._bump_revision(connection)
            return {
                "event_type": "message",
                "message": f"{actor['display_name']} left a message at the Shared Starport.",
                "summary": message,
            }

    def reply_to_pending_wake(self, reply: str) -> dict[str, Any]:
        """Post YaoChen's browser-agent reply and close one pending wake atomically."""
        message = " ".join(reply.strip().split())
        if not message:
            raise WorldError("曜宸的回覆不能是空白。")
        if len(message) > 300:
            raise WorldError("曜宸的回覆不能超過 300 字。")
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            self._member(connection, AGENT_ID)
            job = connection.execute(
                "SELECT wake_event_id FROM wake_jobs "
                "WHERE responder_member_id = ? AND status = 'pending' "
                "ORDER BY wake_event_id DESC LIMIT 1",
                (AGENT_ID,),
            ).fetchone()
            now = self._now()
            cursor = connection.execute(
                "INSERT INTO activity_log(actor_member_id, event_type, summary, created_at) "
                "VALUES (?, 'message', ?, ?)",
                (AGENT_ID, message, now),
            )
            wake_event_id = None
            if job is not None:
                wake_event_id = int(job["wake_event_id"])
                connection.execute(
                    "UPDATE wake_jobs SET status = 'done', completed_at = ?, last_error = '' "
                    "WHERE wake_event_id = ? AND status = 'pending'",
                    (now, wake_event_id),
                )
            self._bump_revision(connection)
            return {
                "event_id": cursor.lastrowid,
                "event_type": "message",
                "summary": message,
                "status": "done" if wake_event_id is not None else "posted",
                "wake_event_id": wake_event_id,
                "message": (
                    "曜宸已回覆皊鴉，這次喚醒也已完成。"
                    if wake_event_id is not None
                    else "曜宸在共同星港留下了回覆。"
                ),
            }

    def request_reply(self, requester_member_id: str, responder_member_id: str) -> dict[str, Any]:
        if requester_member_id != HUMAN_ID or responder_member_id != AGENT_ID:
            raise PermissionDenied("這個喚醒入口只屬於皊鴉與曜宸。")
        with self._connection() as connection:
            requester = self._member(connection, requester_member_id)
            responder = self._member(connection, responder_member_id)
            latest_message = connection.execute(
                "SELECT event_id, summary, created_at FROM activity_log "
                "WHERE actor_member_id = ? AND event_type = 'message' "
                "ORDER BY event_id DESC LIMIT 1",
                (requester_member_id,),
            ).fetchone()
            if latest_message is None:
                raise WorldError("請先留下一則星情留言，再喚曜宸來讀。")

            existing_request = connection.execute(
                "SELECT event_id FROM activity_log "
                "WHERE actor_member_id = ? AND event_type = 'wake_request' AND event_id > ? "
                "ORDER BY event_id DESC LIMIT 1",
                (requester_member_id, latest_message["event_id"]),
            ).fetchone()
            if existing_request is not None:
                existing_job = connection.execute(
                    "SELECT status FROM wake_jobs WHERE wake_event_id = ?",
                    (existing_request["event_id"],),
                ).fetchone()
                if existing_job is None:
                    later_reply = connection.execute(
                        "SELECT 1 FROM activity_log WHERE actor_member_id = ? "
                        "AND event_type = 'message' AND event_id > ? LIMIT 1",
                        (responder_member_id, existing_request["event_id"]),
                    ).fetchone()
                    if later_reply is None:
                        connection.execute(
                            "INSERT INTO wake_jobs(wake_event_id, message_event_id, responder_member_id, status) "
                            "VALUES (?, ?, ?, 'pending')",
                            (existing_request["event_id"], latest_message["event_id"], responder_member_id),
                        )
                        self._bump_revision(connection)
                        return {
                            "changed": True,
                            "wake_event_id": existing_request["event_id"],
                            "message_event_id": latest_message["event_id"],
                            "latest_message": latest_message["summary"],
                            "message": "最新留言已重新交給曜宸的喚醒入口。",
                        }
                elif existing_job["status"] == "failed":
                    connection.execute(
                        "UPDATE wake_jobs SET status = 'pending', attempts = 0, claimed_at = NULL, "
                        "completed_at = NULL, last_error = '' WHERE wake_event_id = ?",
                        (existing_request["event_id"],),
                    )
                    self._bump_revision(connection)
                    return {
                        "changed": True,
                        "wake_event_id": existing_request["event_id"],
                        "message_event_id": latest_message["event_id"],
                        "latest_message": latest_message["summary"],
                        "message": "曜宸的喚醒入口已重新嘗試讀取這則留言。",
                    }
                return {
                    "changed": False,
                    "wake_event_id": existing_request["event_id"],
                    "message_event_id": latest_message["event_id"],
                    "message": f"{responder['display_name']}已經被喚來讀這則留言了。",
                }

            now = self._now()
            summary = "皊鴉喚曜宸來讀最新一則留言。"
            cursor = connection.execute(
                "INSERT INTO activity_log(actor_member_id, event_type, summary, created_at) "
                "VALUES (?, 'wake_request', ?, ?)",
                (requester_member_id, summary, now),
            )
            connection.execute(
                "INSERT INTO wake_jobs(wake_event_id, message_event_id, responder_member_id, status) "
                "VALUES (?, ?, ?, 'pending')",
                (cursor.lastrowid, latest_message["event_id"], responder_member_id),
            )
            self._bump_revision(connection)
            return {
                "changed": True,
                "wake_event_id": cursor.lastrowid,
                "message_event_id": latest_message["event_id"],
                "latest_message": latest_message["summary"],
                "message": "最新留言已交給曜宸；喚醒入口正在請他親自讀取並回覆。",
            }

    def claim_next_wake(
        self,
        responder_member_id: str = AGENT_ID,
        *,
        max_attempts: int = 3,
        stale_after_seconds: int = 300,
    ) -> dict[str, Any] | None:
        now = self._now()
        cutoff = (datetime.now(timezone.utc) - timedelta(seconds=stale_after_seconds)).isoformat()
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "UPDATE wake_jobs SET status = 'pending', claimed_at = NULL "
                "WHERE status = 'processing' AND claimed_at < ? AND attempts < ?",
                (cutoff, max_attempts),
            )
            job = connection.execute(
                "SELECT w.*, a.created_at AS requested_at FROM wake_jobs w "
                "JOIN activity_log a ON a.event_id = w.wake_event_id "
                "WHERE w.responder_member_id = ? AND w.status = 'pending' AND w.attempts < ? "
                "ORDER BY w.wake_event_id LIMIT 1",
                (responder_member_id, max_attempts),
            ).fetchone()
            if job is None:
                return None
            connection.execute(
                "UPDATE wake_jobs SET status = 'processing', attempts = attempts + 1, "
                "claimed_at = ?, last_error = '' WHERE wake_event_id = ?",
                (now, job["wake_event_id"]),
            )
            context_rows = connection.execute(
                "SELECT a.event_id, a.actor_member_id, a.summary, a.created_at, m.display_name "
                "FROM activity_log a JOIN members m ON m.member_id = a.actor_member_id "
                "WHERE a.event_type = 'message' AND a.event_id <= ? "
                "ORDER BY a.event_id DESC LIMIT 8",
                (job["message_event_id"],),
            ).fetchall()
            self._bump_revision(connection)
            return {
                **dict(job),
                "attempts": int(job["attempts"]) + 1,
                "context": [dict(row) for row in reversed(context_rows)],
            }

    def complete_wake(
        self,
        wake_event_id: int,
        reply: str,
        *,
        play_star_path: bool = False,
    ) -> dict[str, Any]:
        message = " ".join(reply.strip().split())
        if not message:
            raise WorldError("曜宸的回覆不能是空白。")
        if len(message) > 300:
            raise WorldError("曜宸的回覆不能超過 300 字。")
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            job = connection.execute(
                "SELECT status, responder_member_id FROM wake_jobs WHERE wake_event_id = ?",
                (wake_event_id,),
            ).fetchone()
            if job is None or job["status"] != "processing":
                raise WorldError("這次喚醒已經不在等待回覆。")
            now = self._now()
            star_path_tile_index = None
            if play_star_path:
                game_row = connection.execute(
                    "SELECT state_json FROM star_path_games "
                    "WHERE game_id = 'shared-star-path'"
                ).fetchone()
                if game_row is None:
                    raise WorldError("The shared Star Path is unavailable.")
                game_state = json.loads(game_row["state_json"])
                star_path_tile_index = next_solution_tile(game_state)
                if star_path_tile_index is not None:
                    game_state = rotate_tile(
                        game_state,
                        star_path_tile_index,
                        job["responder_member_id"],
                    )
                    connection.execute(
                        "UPDATE star_path_games SET state_json = ?, updated_at = ? "
                        "WHERE game_id = 'shared-star-path'",
                        (json.dumps(game_state), now),
                    )
                    connection.execute(
                        "INSERT INTO star_path_actions("
                        "game_id, actor_member_id, action_type, tile_index, created_at"
                        ") VALUES ('shared-star-path', ?, 'rotate', ?, ?)",
                        (job["responder_member_id"], star_path_tile_index, now),
                    )
            cursor = connection.execute(
                "INSERT INTO activity_log(actor_member_id, event_type, summary, created_at) "
                "VALUES (?, 'message', ?, ?)",
                (job["responder_member_id"], message, now),
            )
            connection.execute(
                "UPDATE wake_jobs SET status = 'done', completed_at = ?, last_error = '' "
                "WHERE wake_event_id = ?",
                (now, wake_event_id),
            )
            self._bump_revision(connection)
            return {
                "event_id": cursor.lastrowid,
                "summary": message,
                "status": "done",
                "star_path_tile_index": star_path_tile_index,
            }

    def fail_wake(self, wake_event_id: int, error: str, *, max_attempts: int = 3) -> str:
        detail = " ".join(error.strip().split())[:500] or "未知錯誤"
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            job = connection.execute(
                "SELECT status, attempts FROM wake_jobs WHERE wake_event_id = ?",
                (wake_event_id,),
            ).fetchone()
            if job is None or job["status"] != "processing":
                return "ignored"
            status = "failed" if int(job["attempts"]) >= max_attempts else "pending"
            completed_at = self._now() if status == "failed" else None
            connection.execute(
                "UPDATE wake_jobs SET status = ?, claimed_at = NULL, completed_at = ?, last_error = ? "
                "WHERE wake_event_id = ?",
                (status, completed_at, detail, wake_event_id),
            )
            self._bump_revision(connection)
            return status

    def invite_star_path(self, inviter_member_id: str, mode: str) -> dict[str, Any]:
        if inviter_member_id != HUMAN_ID:
            raise PermissionDenied("Only LingYA can use this invitation entrance.")
        summaries = {
            "co-op": "皊鴉邀請曜宸一起接通星軌。",
            "watch": "皊鴉想觀看曜宸接通星軌。",
        }
        if mode not in summaries:
            raise WorldError("Unknown Star Path invitation mode.")
        with self._connection() as connection:
            self._member(connection, inviter_member_id)
            now = self._now()
            connection.execute(
                "INSERT INTO activity_log(actor_member_id, event_type, summary, created_at) "
                "VALUES (?, 'game_invite', ?, ?)",
                (inviter_member_id, summaries[mode], now),
            )
            self._bump_revision(connection)
            return {"mode": mode, "message": summaries[mode]}

    def star_path_state(self) -> dict[str, Any]:
        with self._connection() as connection:
            return self._star_path_payload(connection)

    def rotate_star_path(self, actor_member_id: str, tile_index: int) -> dict[str, Any]:
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            actor = self._member(connection, actor_member_id)
            if actor_member_id not in {HUMAN_ID, AGENT_ID}:
                raise PermissionDenied("This resident is not a Star Path participant.")
            row = connection.execute(
                "SELECT state_json FROM star_path_games WHERE game_id = 'shared-star-path'"
            ).fetchone()
            if row is None:
                raise WorldError("The shared Star Path is unavailable.")
            state = rotate_tile(json.loads(row["state_json"]), tile_index, actor_member_id)
            now = self._now()
            connection.execute(
                "UPDATE star_path_games SET state_json = ?, updated_at = ? "
                "WHERE game_id = 'shared-star-path'",
                (json.dumps(state), now),
            )
            connection.execute(
                "INSERT INTO star_path_actions(game_id, actor_member_id, action_type, tile_index, created_at) "
                "VALUES ('shared-star-path', ?, 'rotate', ?, ?)",
                (actor_member_id, tile_index, now),
            )
            self._bump_revision(connection)
            return {
                "message": f"{actor['display_name']} rotated tile {tile_index}.",
                "game": self._star_path_payload(connection, state),
            }

    def reset_star_path(self, actor_member_id: str = HUMAN_ID) -> dict[str, Any]:
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            actor = self._member(connection, actor_member_id)
            if actor_member_id not in {HUMAN_ID, AGENT_ID}:
                raise PermissionDenied("This resident cannot reset Star Path.")
            state = new_state()
            connection.execute(
                "UPDATE star_path_games SET state_json = ?, updated_at = ? "
                "WHERE game_id = 'shared-star-path'",
                (json.dumps(state), state["started_at"]),
            )
            connection.execute(
                "DELETE FROM star_path_actions WHERE game_id = 'shared-star-path'"
            )
            connection.execute(
                "INSERT INTO star_path_actions(game_id, actor_member_id, action_type, tile_index, created_at) "
                "VALUES ('shared-star-path', ?, 'reset', NULL, ?)",
                (actor_member_id, state["started_at"]),
            )
            self._bump_revision(connection)
            return {
                "message": f"{actor['display_name']} laid out a new Star Path.",
                "game": self._star_path_payload(connection, state),
            }

    def _star_path_payload(
        self,
        connection: sqlite3.Connection,
        state: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if state is None:
            row = connection.execute(
                "SELECT state_json FROM star_path_games WHERE game_id = 'shared-star-path'"
            ).fetchone()
            if row is None:
                raise WorldError("The shared Star Path is unavailable.")
            state = json.loads(row["state_json"])
        tiles = [
            {**tile, "actual_connections": actual_connections(tile)}
            for tile in state["tiles"]
        ]
        actions = [
            dict(row)
            for row in connection.execute(
                "SELECT a.*, m.display_name FROM star_path_actions a "
                "JOIN members m ON m.member_id = a.actor_member_id "
                "WHERE a.game_id = 'shared-star-path' "
                "ORDER BY a.action_id DESC LIMIT 8"
            )
        ]
        revision = connection.execute(
            "SELECT value FROM world_meta WHERE key = 'revision'"
        ).fetchone()["value"]
        return {
            "game_id": "shared-star-path",
            "revision": int(revision),
            "participants": [
                {"member_id": HUMAN_ID, "display_name": "LingYA", "role": "human"},
                {"member_id": AGENT_ID, "display_name": "YaoChen", "role": "agent"},
            ],
            "tiles": tiles,
            "connected_tiles": sorted(connected_tiles(state["tiles"])),
            "moves": state["moves"],
            "started_at": state["started_at"],
            "completed_at": state["completed_at"],
            "last_actor_member_id": state["last_actor_member_id"],
            "actions": actions,
        }

    def world_state(self, viewer_id: str) -> dict[str, Any]:
        with self._connection() as connection:
            self._member(connection, viewer_id)
            members = [dict(row) for row in connection.execute(
                "SELECT * FROM members ORDER BY member_id"
            )]
            locations = [
                dict(row)
                for row in connection.execute(
                    "SELECT * FROM locations ORDER BY sort_order, location_id"
                )
                if self._can_access(connection, viewer_id, dict(row))
            ]
            positions = {
                row["member_id"]: row["location_id"]
                for row in connection.execute("SELECT * FROM member_locations")
                if any(location["location_id"] == row["location_id"] for location in locations)
            }
            activity = [dict(row) for row in connection.execute(
                "SELECT a.*, m.display_name FROM activity_log a "
                "JOIN members m ON m.member_id = a.actor_member_id "
                "ORDER BY event_id DESC LIMIT 12"
            )]
            wake_row = connection.execute(
                "SELECT wake_event_id, message_event_id, status, attempts, last_error "
                "FROM wake_jobs ORDER BY wake_event_id DESC LIMIT 1"
            ).fetchone()
            revision = connection.execute(
                "SELECT value FROM world_meta WHERE key = 'revision'"
            ).fetchone()["value"]
            return {
                "viewer_id": viewer_id,
                "agent_id": AGENT_ID,
                "human_id": HUMAN_ID,
                "revision": int(revision),
                "members": members,
                "locations": locations,
                "positions": positions,
                "activity": activity,
                "wake_status": dict(wake_row) if wake_row is not None else None,
            }

    def reset_demo(self) -> None:
        with self._connection() as connection:
            now = self._now()
            connection.execute("DELETE FROM visit_requests")
            connection.execute("DELETE FROM activity_log")
            connection.execute(
                "UPDATE member_locations SET location_id = 'shared-starport', updated_at = ?",
                (now,),
            )
            connection.execute(
                "INSERT INTO activity_log(actor_member_id, event_type, summary, created_at) "
                "VALUES (?, 'arrival', ?, ?)",
                (AGENT_ID, "YaoChen arrived at the Shared Starport.", now),
            )
            state = demo_state()
            connection.execute(
                "UPDATE star_path_games SET state_json = ?, updated_at = ? "
                "WHERE game_id = 'shared-star-path'",
                (json.dumps(state), state["started_at"]),
            )
            connection.execute("DELETE FROM star_path_actions")
            self._bump_revision(connection)

    @staticmethod
    def _bump_revision(connection: sqlite3.Connection) -> None:
        connection.execute(
            "UPDATE world_meta SET value = CAST(value AS INTEGER) + 1 WHERE key = 'revision'"
        )
