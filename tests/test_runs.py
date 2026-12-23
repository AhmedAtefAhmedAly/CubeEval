"""Checks that a saved attempt holds what is needed to repeat and verify it."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cubeeval import protocol, runs  # noqa: E402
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


class LeaderboardTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())

    def cube(self, player, ladder, number, level, solve):
        session = Session(renderer=None, publish=lambda event: None, length=level, seed=number, player=player)
        if solve:
            session.call("turn", {"moves": [inverse(m) for m in reversed(session.scramble)]})
        session.call("submit")
        return runs.save(session, Model(player, "http://x", "x"),
                         ladder={"id": ladder, "cube": number, "level": level}, folder=self.folder)

    def test_models_are_ranked_by_highest_level_solved(self):
        for number, (level, solve) in enumerate([(1, True), (3, True), (6, False)], start=1):
            self.cube("climber", "20261223-100000", number, level, solve)
        self.cube("stuck", "20261223-110000", 1, 1, False)
        self.cube("stuck", "20261223-110000", 2, 1, False)
        board = runs.leaderboard({"climber": {"label": "Climber", "size": 2, "open": True}}, self.folder)
        self.assertEqual([row["name"] for row in board], ["climber", "stuck"])
        top = board[0]
        self.assertEqual((top["label"], top["highest"], top["solved"], top["cubes"]), ("Climber", 3, 2, 3))
        self.assertEqual([(level["level"], level["solved"], level["tried"]) for level in top["levels"]],
                         [(1, 1, 1), (3, 1, 1), (6, 0, 1)])
        self.assertEqual([[cube["solved"] for cube in level["cubes"]] for level in top["levels"]], [[True], [True], [False]])
        self.assertTrue(all(cube["id"].startswith("models/climber/") for level in top["levels"] for cube in level["cubes"]))
        self.assertEqual((board[1]["highest"], board[1]["solved"], board[1]["moves_when_solved"]), (0, 0, None))

    def test_cost_comes_from_tokens_and_the_models_price(self):
        data = {"result": {"tokens": {"in": 2_000_000, "out": 1_000_000}}}
        self.assertAlmostEqual(runs.cost(data, (0.10, 0.50)), 0.70)
        self.assertIsNone(runs.cost(data, None))
        self.assertIsNone(runs.cost({"result": {}}, (0.10, 0.50)))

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

    def test_only_a_models_latest_ladder_counts(self):
        self.cube("m", "20261223-100000", 1, 1, True)
        self.cube("m", "20261224-100000", 1, 1, False)
        [row] = runs.leaderboard({}, self.folder)
        self.assertEqual((row["highest"], row["cubes"]), (0, 1))

    def test_single_runs_people_and_old_rules_do_not_count(self):
        runs.save(solved_session(player="m"), Model("m", "http://x", "x"), folder=self.folder)
        runs.save(solved_session(person=True, player="Ahmed"), folder=self.folder)
        old = self.cube("m", "20261223-100000", 1, 1, True)
        data = json.loads(old.read_text())
        data["rules_version"] = protocol.VERSION - 1
        old.write_text(json.dumps(data))
        self.assertEqual(runs.leaderboard({}, self.folder), [])


class BrowseTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.path = runs.save(solved_session(player="Test Model"), MODEL, folder=self.folder)
        self.id = self.path.relative_to(self.folder).with_suffix("").as_posix()

    def test_the_summary_describes_a_run_and_gives_its_id(self):
        [summary] = runs.summaries(self.folder)
        self.assertEqual(summary["id"], self.id)
        self.assertEqual((summary["player"], summary["person"]), ("Test Model", False))
        self.assertEqual((summary["solved"], summary["moves"], summary["scramble_length"]), (True, 3, 3))

    def test_a_run_loads_by_its_id(self):
        self.assertEqual(runs.load(self.id, self.folder)["cube"]["seed"], 7)

    def test_an_id_that_is_not_a_run_loads_nothing(self):
        for bad in ("../secrets", "models/../../etc/passwd", "models/test-model/nothing", ""):
            self.assertIsNone(runs.load(bad, self.folder), bad)


if __name__ == "__main__":
    unittest.main()
