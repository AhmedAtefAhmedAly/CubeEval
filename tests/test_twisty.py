"""Checks that the on-screen cube's state reads back as the simulator's.

Each example below was recorded from the real cubing.js twisty player after
it was given the moves on the left: edge pieces, edge twists, corner pieces,
corner twists.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cubeeval.cube import SOLVED, Cube  # noqa: E402
from cubeeval.twisty import pattern_to_state  # noqa: E402

RECORDED = {
    "": [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11], [0] * 12, [0, 1, 2, 3, 4, 5, 6, 7], [0] * 8],
    "U": [[1, 2, 3, 0, 4, 5, 6, 7, 8, 9, 10, 11], [0] * 12, [1, 2, 3, 0, 4, 5, 6, 7], [0] * 8],
    "R": [[0, 8, 2, 3, 4, 10, 6, 7, 5, 9, 1, 11], [0] * 12,
          [4, 0, 2, 3, 7, 5, 6, 1], [2, 1, 0, 0, 1, 0, 0, 2]],
    "F": [[9, 1, 2, 3, 8, 5, 6, 7, 0, 4, 10, 11], [1, 0, 0, 0, 1, 0, 0, 0, 1, 1, 0, 0],
          [3, 1, 2, 5, 0, 4, 6, 7], [1, 0, 0, 2, 2, 1, 0, 0]],
    "D": [[0, 1, 2, 3, 7, 4, 5, 6, 8, 9, 10, 11], [0] * 12, [0, 1, 2, 3, 5, 6, 7, 4], [0] * 8],
    "L": [[0, 1, 2, 11, 4, 5, 6, 9, 8, 3, 10, 7], [0] * 12,
          [0, 1, 6, 2, 4, 3, 5, 7], [0, 0, 2, 1, 0, 2, 1, 0]],
    "B": [[0, 1, 10, 3, 4, 5, 11, 7, 8, 9, 6, 2], [0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 1],
          [0, 7, 1, 3, 4, 5, 2, 6], [0, 2, 1, 0, 0, 0, 2, 1]],
    "U'": [[3, 0, 1, 2, 4, 5, 6, 7, 8, 9, 10, 11], [0] * 12, [3, 0, 1, 2, 4, 5, 6, 7], [0] * 8],
    "R2": [[0, 5, 2, 3, 4, 1, 6, 7, 10, 9, 8, 11], [0] * 12, [7, 4, 2, 3, 1, 5, 6, 0], [0] * 8],
    "R U": [[8, 2, 3, 0, 4, 10, 6, 7, 5, 9, 1, 11], [0] * 12,
            [0, 2, 3, 4, 7, 5, 6, 1], [1, 0, 0, 2, 1, 0, 0, 2]],
    "F R U' L2 D B'": [[3, 9, 4, 7, 2, 8, 1, 6, 5, 11, 0, 10], [0, 1, 0, 0, 0, 1, 1, 0, 0, 0, 0, 1],
                       [5, 4, 1, 6, 3, 2, 7, 0], [2, 0, 0, 0, 2, 0, 0, 2]],
    "R U R' U' F2 D L' B U2 R' D2 F": [[6, 5, 4, 8, 2, 11, 7, 9, 10, 3, 0, 1],
                                        [1, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 1],
                                        [3, 1, 5, 4, 6, 0, 2, 7], [0, 0, 0, 0, 2, 1, 1, 2]],
}


def as_pattern(edge_pieces, edge_twists, corner_pieces, corner_twists):
    return {
        "EDGES": {"pieces": edge_pieces, "orientation": edge_twists},
        "CORNERS": {"pieces": corner_pieces, "orientation": corner_twists},
        "CENTERS": {"pieces": [0, 1, 2, 3, 4, 5], "orientation": [0] * 6},
    }


class TwistyTests(unittest.TestCase):
    def test_solved_pattern_reads_as_solved(self):
        self.assertEqual(pattern_to_state(as_pattern(*RECORDED[""])), SOLVED)

    def test_every_recorded_pattern_matches_the_simulator(self):
        for moves, recorded in RECORDED.items():
            expected = Cube().apply_all(moves.split()).to_string()
            self.assertEqual(pattern_to_state(as_pattern(*recorded)), expected, moves)


if __name__ == "__main__":
    unittest.main()
