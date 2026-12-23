"""Checks that the cube in the browser follows the same rules as the cube in Python.

The same games, good calls and bad, are played through both. Every reply, every
move applied and every cube state has to match. Needs node; skipped without it.
"""
import json
import os
import random
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cubeeval import protocol  # noqa: E402
from cubeeval.cube import MOVES, Cube  # noqa: E402
from cubeeval.session import OPPOSITE, Session, make_scramble  # noqa: E402
from cubeeval.tools import for_web, tools_for  # noqa: E402

HERE = os.path.dirname(__file__)


def random_call(rng):
    kind = rng.random()
    if kind < 0.55:
        return ["turn", {"moves": [rng.choice(MOVES) for _ in range(rng.randint(1, 5))]}]
    if kind < 0.80:
        return ["rotate_view", {"direction": rng.choice(["left", "right", "up", "down"])}]
    return rng.choice([
        ["turn", {"moves": ["r", "U'", "f2"]}],            # capitals do not matter
        ["TURN", {"moves": "R U"}],                        # moves as one string
        ["turn", {"moves": ["R", "X"]}],                   # not a move
        ["turn", {"moves": []}],                           # nothing to turn
        ["turn", {}],                                      # argument missing
        ["rotate_view", {"direction": "sideways"}],        # not a direction
        ["rotate_view", {}],
        ["look", {}],                                      # a person has no look
        ["submit", {"moves": ["R"]}],                      # argument not taken
        ["fly", {}],                                       # not a tool
    ])


def games(count=40, seed=5):
    rng = random.Random(seed)
    made = []
    for number in range(count):
        scramble = make_scramble(rng.choice(protocol.LADDER), number)
        calls = [random_call(rng) for _ in range(rng.randint(3, 14))]
        if number % 4 == 0:   # some games undo the scramble and so end solved
            from cubeeval.cube import inverse
            calls = [["turn", {"moves": [inverse(m) for m in reversed(scramble)]}]]
        calls += [["submit", {}], ["turn", {"moves": ["R"]}]]   # and nothing works after submit
        made.append({"scramble": scramble, "calls": calls})
    return made


def without_time(text):
    return re.sub(r"[0-9.]+ seconds", "N seconds", text)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class BrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.games = games()
        given = json.dumps({"tools": for_web(tools_for(person=True)), "games": cls.games})
        done = subprocess.run(["node", os.path.join(HERE, "browser_check.mjs")], input=given,
                              capture_output=True, text=True, check=True)
        cls.browser = json.loads(done.stdout)

    def test_every_call_gets_the_same_reply_and_leaves_the_same_cube(self):
        compared = 0
        for game, played in zip(self.games, self.browser["played"]):
            session = Session(renderer=None, publish=lambda event: None, person=True, scramble=game["scramble"])
            self.assertEqual(played["start"], session.cube.to_string())
            for (name, arguments), theirs in zip(game["calls"], played["entries"]):
                ours = session.call(name, arguments)
                where = f"{name} {arguments} after {game['scramble']}"
                self.assertEqual(theirs["ok"], ours["ok"], where)
                self.assertEqual(without_time(theirs["text"]), without_time(ours["text"]), where)
                self.assertEqual(theirs["tool"], ours["tool"], where)
                self.assertEqual(theirs["applied"], ours["applied"], where)
                self.assertEqual(theirs["state"], ours["state"], where)
                self.assertEqual(theirs["camera"], ours["camera"], where)
                self.assertEqual((theirs["moves"], theirs["finished"], theirs["solved"]),
                                 (ours["stats"]["moves"], ours["stats"]["finished"], ours["stats"]["solved"]), where)
                compared += 1
        self.assertGreater(compared, 250)

    def test_some_games_end_solved_and_some_do_not(self):
        endings = {entry["solved"] for played in self.browser["played"] for entry in played["entries"]
                   if entry["tool"] == "submit" and entry["ok"]}
        self.assertEqual(endings, {True, False})

    def test_browser_scrambles_follow_the_same_rules(self):
        for moves in self.browser["scrambles"]:
            self.assertEqual(len(moves), 20)
            self.assertTrue(all(move in MOVES for move in moves))
            for i in range(1, 20):
                self.assertNotEqual(moves[i][0], moves[i - 1][0])
                if i > 1 and OPPOSITE[moves[i][0]] == moves[i - 1][0]:
                    self.assertNotEqual(moves[i][0], moves[i - 2][0])
            self.assertEqual(len(Cube().apply_all(moves).to_string()), 54)


if __name__ == "__main__":
    unittest.main()
