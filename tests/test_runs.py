"""Checks that a saved attempt holds what is needed to repeat and verify it."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cubeeval import database, protocol, runs  # noqa: E402
from cubeeval.cube import Cube, inverse  # noqa: E402
from cubeeval.models import Model  # noqa: E402
from cubeeval.session import Session  # noqa: E402

MODEL = Model(name="Test Model", url="http://127.0.0.1:8000/v1", model="some/model", key_env="SECRET_KEY")


def solved_session(**options):
    session = Session(renderer=None, publish=lambda event: None, length=3, seed=7, **options)
    session.call("turn", {"moves": [inverse(m) for m in reversed(session.scramble)]})
    session.call("submit")
    return session


class SaveTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def test_a_models_attempt_is_saved_with_its_rules_and_result(self):
        path = runs.save(solved_session(player="Test Model"), MODEL, folder=self.folder)
        data = json.loads(path.read_text())
        self.assertEqual(data["player"], {"name": "Test Model", "person": False,
                                          "model": "some/model", "url": "http://127.0.0.1:8000/v1"})
        self.assertEqual(data["rules_version"], protocol.VERSION)
        self.assertEqual(data["rules"]["instructions"], protocol.INSTRUCTIONS)
        self.assertEqual(data["rules"]["temperature"], protocol.TEMPERATURE)
        self.assertIsNone(data["ladder"])
        self.assertTrue(data["result"]["solved"])
        self.assertEqual(data["result"]["moves"], 3)

    def test_the_api_key_is_never_saved(self):
        path = runs.save(solved_session(player="Test Model"), MODEL, folder=self.folder)
        self.assertNotIn("SECRET_KEY", path.read_text())

    def test_the_saved_moves_replay_to_the_saved_final_state(self):
        data = runs.record(solved_session())
        cube = Cube(data["cube"]["start_state"]).apply_all(data["result"]["cube_moves"])
        self.assertEqual(cube.to_string(), data["result"]["final_state"])
        self.assertEqual(data["cube"]["start_state"], Cube().apply_all(data["cube"]["scramble"]).to_string())

    def test_every_step_records_the_cube_state_after_it(self):
        data = runs.record(solved_session())
        self.assertTrue(all(len(entry["state"]) == 54 for entry in data["log"]))
        self.assertEqual(data["log"][-1]["state"], data["result"]["final_state"])

    def test_a_ladder_cube_records_its_place_on_the_ladder(self):
        place = {"id": "20261223-100000", "cube": 2, "level": 3}
        self.assertEqual(runs.record(solved_session(player="Test Model"), MODEL, ladder=place)["ladder"], place)

    def test_a_persons_attempt_is_saved_under_their_name(self):
        path = runs.save(solved_session(person=True, player="Ahmed A."), folder=self.folder)
        data = json.loads(path.read_text())
        self.assertEqual(path.parent, self.folder / "people" / "ahmed-a")
        self.assertTrue(path.name.endswith("-seed7.json"))
        self.assertEqual(data["player"], {"name": "Ahmed A.", "person": True})
        self.assertEqual(data["tools"], ["rotate_view", "turn", "submit"])

    def test_saved_attempts_load_back_oldest_first(self):
        model_run = runs.save(solved_session(player="Test Model"), MODEL, folder=self.folder)
        runs.save(solved_session(person=True, player="Ahmed"), folder=self.folder)
        self.assertEqual(model_run.parent, self.folder / "models" / "test-model")
        self.assertEqual(len(runs.load_all(self.folder)), 2)


class LadderTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def cube(self, player, ladder, number, level, solve):
        session = Session(renderer=None, publish=lambda event: None, length=level, seed=number, player=player)
        if solve:
            session.call("turn", {"moves": [inverse(m) for m in reversed(session.scramble)]})
        session.call("submit")
        return runs.save(session, Model(player, "http://x", "x"),
                         ladder={"id": ladder, "cube": number, "level": level}, folder=self.folder)

    def test_a_ladder_is_finished_when_a_level_is_failed_ten_times_or_the_top_is_solved(self):
        self.assertFalse(runs.finished({1: [False] * 9}))
        self.assertTrue(runs.finished({1: [False] * 10}))
        self.assertFalse(runs.finished({1: [False, True]}))
        self.assertFalse(runs.finished({1: [True], 3: [True], 6: [False] * 4}))
        self.assertTrue(runs.finished({1: [True], 3: [True], 6: [False] * 10}))
        self.assertTrue(runs.finished({1: [True], 3: [True], 6: [True], 10: [True], 20: [False, True]}))

    def test_an_unfinished_ladder_can_be_picked_up_where_it_stopped(self):
        self.cube("m", "20261223-100000", 1, 1, True)
        self.cube("m", "20261223-100000", 2, 3, False)
        ladder, played = runs.unfinished_ladder("m", self.folder)
        self.assertEqual((ladder, played), ("20261223-100000", {1: [True], 3: [False]}))
        self.assertEqual(runs.unfinished_ladder("nobody", self.folder), (None, {}))

    def test_only_a_models_latest_ladder_under_the_current_rules_counts(self):
        self.cube("m", "20261223-100000", 1, 1, True)
        self.cube("m", "20261224-100000", 1, 1, False)
        runs.save(solved_session(player="m"), Model("m", "http://x", "x"), folder=self.folder)   # not a ladder cube
        ladder, cubes = runs.ladders(self.folder)["m"]
        self.assertEqual((ladder, [bool(data["result"]["solved"]) for data in cubes]), ("20261224-100000", [False]))
        for path in self.folder.glob("models/m/*.json"):
            data = json.loads(path.read_text())
            data["rules_version"] = protocol.VERSION - 1
            path.write_text(json.dumps(data))
        self.assertEqual(runs.ladders(self.folder), {})


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def test_a_saved_run_goes_by_its_path_under_the_runs_folder(self):
        path = runs.save(solved_session(player="Test Model"), MODEL, folder=self.folder)
        [(run_id, data)] = runs.saved(self.folder)
        self.assertEqual(run_id, runs.run_id(path, self.folder))
        self.assertTrue(run_id.startswith("models/test-model/") and run_id.endswith("-seed7"))
        self.assertEqual(data["cube"]["seed"], 7)

    def test_a_ladder_cube_becomes_a_row_with_the_whole_record(self):
        path = runs.save(solved_session(player="m"), Model("m", "http://x", "x"),
                         ladder={"id": "20261223-100000", "cube": 4, "level": 3}, folder=self.folder)
        data = json.loads(path.read_text())
        row = database.run_row("models/m/x", data)
        self.assertEqual((row["id"], row["model"], row["ladder"], row["cube"], row["level"]),
                         ("models/m/x", "m", "20261223-100000", 4, 3))
        self.assertEqual((row["solved"], row["submitted"], row["moves"], row["rules_version"]),
                         (True, True, 3, protocol.VERSION))
        self.assertEqual(row["record"], data)

    def test_a_model_becomes_a_row_with_its_price(self):
        priced = Model("p", "http://x", "x", label="P", size=8, open=True, price=(0.1, 0.5))
        self.assertEqual(database.model_row(priced), {"name": "p", "label": "P", "size": 8, "open": True,
                                                      "price_in": 0.1, "price_out": 0.5, "logo": None})
        self.assertEqual(database.model_row(Model("q", "http://x", "x"))["price_in"], None)

    def test_only_ladder_cubes_are_sent_and_nothing_without_the_secret_key(self):
        single = json.loads(runs.save(solved_session(player="m"), MODEL, folder=self.folder).read_text())
        self.assertFalse(database.send_run("models/m/x", single))
        cube = {**single, "ladder": {"id": "a", "cube": 1, "level": 1}}
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(database.can_write())
            with self.assertRaises(database.DatabaseError):
                database.send_run("models/m/x", cube)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class BoardTests(unittest.TestCase):
    """The page's own ranking, run in node."""

    def board(self, models, cubes):
        done = subprocess.run(["node", os.path.join(os.path.dirname(__file__), "board_check.mjs")],
                              input=json.dumps({"models": models, "cubes": cubes}),
                              capture_output=True, text=True, check=True)
        return json.loads(done.stdout)

    def cube(self, model, ladder, number, level, solved, moves=3, tokens=(1_000_000, 100_000)):
        return {"id": f"models/{model}/{ladder}-{number}", "model": model, "ladder": ladder, "cube": number,
                "level": level, "solved": solved, "submitted": True, "moves": moves, "looks": 2, "seconds": 1.0,
                "tokens_in": tokens[0], "tokens_out": tokens[1]}

    def test_models_are_ranked_by_highest_level_then_fewer_cubes(self):
        cubes = [self.cube("slow", "a", 1, 1, False), self.cube("slow", "a", 2, 1, True), self.cube("slow", "a", 3, 3, True),
                 self.cube("quick", "a", 1, 1, True), self.cube("quick", "a", 2, 3, True),
                 self.cube("stuck", "a", 1, 1, False)]
        board = self.board([{"name": "quick", "label": "Quick", "size": 2, "open": True,
                             "price_in": 0.1, "price_out": 0.5}], cubes)
        self.assertEqual([row["name"] for row in board], ["quick", "slow", "stuck"])
        top = board[0]
        self.assertEqual((top["label"], top["highest"], top["solved"], top["cubes"]), ("Quick", 3, 2, 2))
        self.assertEqual([(level["level"], level["solved"], level["tried"]) for level in top["levels"]], [(1, 1, 1), (3, 1, 1)])
        self.assertAlmostEqual(top["levels"][0]["cost"], 0.15)
        self.assertIsNone(board[1]["levels"][0]["cost"])
        self.assertEqual((board[2]["highest"], board[2]["moves_when_solved"]), (0, None))

    def test_only_a_models_latest_ladder_counts(self):
        [row] = self.board([], [self.cube("m", "20261223-100000", 1, 1, True), self.cube("m", "20261224-100000", 1, 1, False)])
        self.assertEqual((row["highest"], row["cubes"]), (0, 1))


if __name__ == "__main__":
    unittest.main()
