from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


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

                CREATE TABLE IF NOT EXISTS world_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            self._seed(connection)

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
            self._bump_revision(connection)

    @staticmethod
    def _bump_revision(connection: sqlite3.Connection) -> None:
        connection.execute(
            "UPDATE world_meta SET value = CAST(value AS INTEGER) + 1 WHERE key = 'revision'"
        )

