from __future__ import annotations

import random
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any


DIRECTIONS = ("N", "E", "S", "W")
OFFSETS = {
    "N": (-1, 0),
    "E": (0, 1),
    "S": (1, 0),
    "W": (0, -1),
}
OPPOSITE = {"N": "S", "E": "W", "S": "N", "W": "E"}
START_INDEX = 3
END_INDEX = 5
PATH_TEMPLATES = (
    (3, 0, 1, 2, 5),
    (3, 6, 7, 8, 5),
    (3, 4, 1, 2, 5),
    (3, 4, 7, 8, 5),
    (3, 0, 1, 4, 5),
    (3, 6, 7, 4, 5),
)
FILLER_SHAPES = (
    ("N", "S"),
    ("E", "W"),
    ("N", "E"),
    ("E", "S"),
    ("S", "W"),
    ("W", "N"),
)


def new_state(rng: random.Random | None = None) -> dict[str, Any]:
    rng = rng or random.SystemRandom()
    template = rng.choice(PATH_TEMPLATES)
    path_connections: dict[int, list[str]] = {}
    for path_index, cell_index in enumerate(template):
        previous = (
            "W"
            if path_index == 0
            else _direction_between(cell_index, template[path_index - 1])
        )
        following = (
            "E"
            if path_index == len(template) - 1
            else _direction_between(cell_index, template[path_index + 1])
        )
        path_connections[cell_index] = [previous, following]

    tiles = [
        {
            "connections": path_connections.get(index)
            or list(rng.choice(FILLER_SHAPES)),
            "rotation": rng.randrange(4),
        }
        for index in range(9)
    ]
    attempts = 0
    while is_solved(tiles) and attempts < 12:
        for tile in tiles:
            tile["rotation"] = rng.randrange(4)
        attempts += 1
    if is_solved(tiles):
        while "W" in actual_connections(tiles[START_INDEX]):
            tiles[START_INDEX]["rotation"] = (
                int(tiles[START_INDEX]["rotation"]) + 1
            ) % 4

    return {
        "version": 1,
        "tiles": tiles,
        "moves": 0,
        "started_at": None,
        "completed_at": None,
        "last_actor_member_id": None,
    }


def demo_state() -> dict[str, Any]:
    """Return the repeatable two-turn board used by the recording reset."""
    tiles = [
        {"connections": ["N", "S"], "rotation": 0}
        for _ in range(9)
    ]
    path_connections = {
        3: ["W", "N"],
        0: ["S", "E"],
        1: ["W", "E"],
        2: ["W", "S"],
        5: ["N", "E"],
    }
    for index, connections in path_connections.items():
        tiles[index] = {"connections": connections, "rotation": 0}

    # One clockwise turn on the start tile, followed by one on the centre
    # tile, completes the path. Ordinary board resets remain random.
    tiles[START_INDEX]["rotation"] = 3
    tiles[0]["rotation"] = 3
    return {
        "version": 1,
        "tiles": tiles,
        "moves": 0,
        "started_at": None,
        "completed_at": None,
        "last_actor_member_id": None,
    }


def rotate_tile(
    state: dict[str, Any],
    tile_index: int,
    actor_member_id: str,
) -> dict[str, Any]:
    if tile_index < 0 or tile_index > 8:
        raise ValueError("tile_index must be between 0 and 8")
    if state.get("completed_at"):
        raise ValueError("This Star Path is already connected.")

    updated = deepcopy(state)
    if not updated.get("started_at"):
        updated["started_at"] = _now()
    tile = updated["tiles"][tile_index]
    tile["rotation"] = (int(tile["rotation"]) + 1) % 4
    updated["moves"] = int(updated.get("moves", 0)) + 1
    updated["last_actor_member_id"] = actor_member_id
    if is_solved(updated["tiles"]):
        updated["completed_at"] = _now()
    return updated


def actual_connections(tile: dict[str, Any]) -> list[str]:
    rotation = int(tile["rotation"])
    return [
        DIRECTIONS[(DIRECTIONS.index(direction) + rotation) % len(DIRECTIONS)]
        for direction in tile["connections"]
    ]


def connected_tiles(tiles: list[dict[str, Any]]) -> set[int]:
    if "W" not in actual_connections(tiles[START_INDEX]):
        return set()
    queue = [START_INDEX]
    visited = {START_INDEX}
    while queue:
        index = queue.pop(0)
        row, column = divmod(index, 3)
        for direction in actual_connections(tiles[index]):
            row_offset, column_offset = OFFSETS[direction]
            next_row = row + row_offset
            next_column = column + column_offset
            if not (0 <= next_row <= 2 and 0 <= next_column <= 2):
                continue
            next_index = next_row * 3 + next_column
            if next_index in visited:
                continue
            if OPPOSITE[direction] not in actual_connections(tiles[next_index]):
                continue
            visited.add(next_index)
            queue.append(next_index)
    return visited


def is_solved(tiles: list[dict[str, Any]]) -> bool:
    return END_INDEX in connected_tiles(tiles) and "E" in actual_connections(
        tiles[END_INDEX]
    )


def next_solution_tile(state: dict[str, Any]) -> int | None:
    """Return one useful clockwise rotation toward the nearest valid path."""
    tiles = state["tiles"]
    if state.get("completed_at") or is_solved(tiles):
        return None

    candidates: list[tuple[int, tuple[int, ...], dict[int, int]]] = []
    for template in PATH_TEMPLATES:
        target_rotations: dict[int, int] = {}
        total_turns = 0
        for path_index, cell_index in enumerate(template):
            required = {
                "W"
                if path_index == 0
                else _direction_between(cell_index, template[path_index - 1]),
                "E"
                if path_index == len(template) - 1
                else _direction_between(cell_index, template[path_index + 1]),
            }
            target_rotation = next(
                (
                    rotation
                    for rotation in range(4)
                    if set(
                        actual_connections(
                            {**tiles[cell_index], "rotation": rotation}
                        )
                    )
                    == required
                ),
                None,
            )
            if target_rotation is None:
                break
            target_rotations[cell_index] = target_rotation
            total_turns += (
                target_rotation - int(tiles[cell_index]["rotation"])
            ) % 4
        else:
            candidates.append((total_turns, template, target_rotations))

    if not candidates:
        return None

    _, template, target_rotations = min(candidates, key=lambda candidate: candidate[0])
    return next(
        (
            cell_index
            for cell_index in template
            if int(tiles[cell_index]["rotation"]) != target_rotations[cell_index]
        ),
        None,
    )


def _direction_between(from_index: int, to_index: int) -> str:
    from_row, from_column = divmod(from_index, 3)
    to_row, to_column = divmod(to_index, 3)
    if to_row - from_row == -1:
        return "N"
    if to_row - from_row == 1:
        return "S"
    if to_column - from_column == 1:
        return "E"
    return "W"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
