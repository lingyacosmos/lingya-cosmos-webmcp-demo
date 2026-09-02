from __future__ import annotations

import random
import unittest
from copy import deepcopy

from cosmos_demo.star_path import (
    START_INDEX,
    demo_state,
    is_solved,
    new_state,
    next_solution_tile,
    rotate_tile,
)


class StarPathCoreTests(unittest.TestCase):
    def test_demo_board_completes_after_one_human_and_one_agent_turn(self) -> None:
        state = demo_state()
        self.assertEqual(next_solution_tile(state), START_INDEX)

        state = rotate_tile(state, START_INDEX, "lingya")
        self.assertEqual(next_solution_tile(state), 0)

        state = rotate_tile(state, 0, "yaochen")
        self.assertTrue(is_solved(state["tiles"]))

    def test_next_solution_tile_moves_a_board_toward_completion(self) -> None:
        state = new_state(random.Random(7))
        turns = 0
        while not is_solved(state["tiles"]):
            tile_index = next_solution_tile(state)
            self.assertIsNotNone(tile_index)
            assert tile_index is not None
            state = rotate_tile(state, tile_index, "yaochen")
            turns += 1
            self.assertLess(turns, 28)

        self.assertIsNone(next_solution_tile(state))

    def test_new_boards_start_unsolved(self) -> None:
        for seed in range(20):
            state = new_state(random.Random(seed))
            self.assertEqual(len(state["tiles"]), 9)
            self.assertFalse(is_solved(state["tiles"]))

    def test_rotate_is_immutable_and_records_actor(self) -> None:
        state = new_state(random.Random(4))
        original = deepcopy(state)

        self.assertIsNone(state["started_at"])

        updated = rotate_tile(state, 2, "lingya")

        self.assertEqual(state, original)
        self.assertEqual(updated["moves"], 1)
        self.assertIsNotNone(updated["started_at"])
        self.assertEqual(updated["last_actor_member_id"], "lingya")
        self.assertEqual(
            updated["tiles"][2]["rotation"],
            (original["tiles"][2]["rotation"] + 1) % 4,
        )

    def test_rotate_rejects_out_of_range_tile(self) -> None:
        state = new_state(random.Random(1))
        with self.assertRaises(ValueError):
            rotate_tile(state, 9, "lingya")

    def test_straight_middle_row_is_solved(self) -> None:
        tiles = [
            {"connections": ["N", "S"], "rotation": 0}
            for _ in range(9)
        ]
        for index in (3, 4, 5):
            tiles[index] = {"connections": ["E", "W"], "rotation": 0}

        self.assertTrue(is_solved(tiles))


if __name__ == "__main__":
    unittest.main()
