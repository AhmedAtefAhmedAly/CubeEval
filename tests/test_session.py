"""Checks the rules of the four tools. Run with: python3 -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cubeeval.cube import Cube, inverse  # noqa: E402
from cubeeval.session import Session  # noqa: E402


def new_session(length=3, seed=7):
    events = []
    return Session(renderer=None, publish=events.append, length=length, seed=seed), events


class TurnTests(unittest.TestCase):
    def test_letters_mean_the_cubes_own_faces_before_the_camera_moves(self):
        session, _ = new_session()
        entry = session.call("turn", {"moves": ["F", "R'", "U2"]})
        self.assertTrue(entry["ok"])
        self.assertEqual(entry["applied"], ["F", "R'", "U2"])

    def test_letters_follow_the_picture_after_the_camera_moves_right(self):
        # One step right, the cube's right face is now in front, its back
        # face is on the right, and so on round the cube.
        session, _ = new_session()
        session.call("rotate_view", {"direction": "right"})
        entry = session.call("turn", {"moves": ["F", "R", "B", "L"]})
        self.assertEqual(entry["applied"], ["R", "B", "L", "F"])

    def test_letters_follow_the_picture_after_the_camera_moves_left(self):
        session, _ = new_session()
        session.call("rotate_view", {"direction": "left"})
        entry = session.call("turn", {"moves": ["F'", "R2"]})
        self.assertEqual(entry["applied"], ["L'", "F2"])

    def test_four_steps_right_is_back_where_it_started(self):
        session, _ = new_session()
        for _ in range(4):
            session.call("rotate_view", {"direction": "right"})
        self.assertEqual(session.call("turn", {"moves": ["F"]})["applied"], ["F"])

    def test_top_and_bottom_keep_their_names_from_any_view(self):
        session, _ = new_session()
        session.call("rotate_view", {"direction": "right"})
        session.call("rotate_view", {"direction": "down"})
        self.assertEqual(session.call("turn", {"moves": ["U", "D'"]})["applied"], ["U", "D'"])

    def test_a_bad_move_turns_nothing(self):
        session, _ = new_session()
        before = session.cube.to_string()
        entry = session.call("turn", {"moves": ["R", "X"]})
        self.assertFalse(entry["ok"])
        self.assertEqual(session.cube.to_string(), before)
        self.assertEqual(session.moves, [])

    def test_moves_given_as_one_string_are_split(self):
        session, _ = new_session()
        self.assertEqual(session.call("turn", {"moves": "R U' F2"})["applied"], ["R", "U'", "F2"])


class AttemptTests(unittest.TestCase):
    def test_undoing_the_scramble_and_submitting_is_solved(self):
        session, events = new_session()
        undo = [inverse(m) for m in reversed(session.scramble)]
        session.call("turn", {"moves": undo})
        entry = session.call("submit")
        self.assertTrue(session.solved)
        self.assertTrue(entry["text"].startswith("Solved. 3 moves"))
        self.assertEqual(len(events), 2)

    def test_undoing_the_scramble_from_a_turned_view_is_solved(self):
        # The same solve typed from one step to the right: every side letter
        # shifts back by one place.
        session, _ = new_session()
        session.call("rotate_view", {"direction": "right"})
        back = {"R": "F", "B": "R", "L": "B", "F": "L", "U": "U", "D": "D"}
        undo = [back[m[0]] + m[1:] for m in (inverse(m) for m in reversed(session.scramble))]
        session.call("turn", {"moves": undo})
        self.assertTrue(session.cube.is_solved())

    def test_a_persons_attempt_has_no_look(self):
        session = Session(renderer=None, publish=lambda event: None, length=3, seed=7, person=True)
        entry = session.call("look")
        self.assertFalse(entry["ok"])
        self.assertIn("rotate_view, turn, submit", entry["text"])
        self.assertNotIn("looks", session.call("submit")["text"])

    def test_a_picture_that_cannot_be_taken_ends_the_attempt_as_no_result(self):
        from cubeeval.tools import PictureUnavailable

        class NoPictures:
            def snapshot(self, camera, moves):
                raise PictureUnavailable("The cube page did not send a picture in time.")

        session = Session(renderer=NoPictures(), publish=lambda event: None, length=3, seed=7)
        entry = session.call("look")
        self.assertFalse(entry["ok"])
        self.assertEqual(session.fault, "The cube page did not send a picture in time.")
        self.assertIsNotNone(session.finished)
        self.assertFalse(session.call("turn", {"moves": ["R"]})["ok"])

    def test_submitting_an_unsolved_cube_is_not_solved(self):
        session, _ = new_session()
        self.assertTrue(session.call("submit")["text"].startswith("Not solved"))

    def test_nothing_works_after_submit(self):
        session, _ = new_session()
        session.call("submit")
        self.assertFalse(session.call("turn", {"moves": ["R"]})["ok"])

    def test_looking_up_when_already_above_changes_nothing(self):
        session, _ = new_session()
        before = session.camera()
        entry = session.call("rotate_view", {"direction": "up"})
        self.assertTrue(entry["ok"])
        self.assertEqual(session.camera(), before)

    def test_a_scramble_never_turns_a_face_again_straight_after_itself_or_its_opposite(self):
        from cubeeval.session import OPPOSITE, make_scramble
        for seed in range(300):
            moves = make_scramble(20, seed)
            self.assertEqual(len(moves), 20)
            for i in range(1, 20):
                self.assertNotEqual(moves[i][0], moves[i - 1][0])
                if i > 1 and OPPOSITE[moves[i][0]] == moves[i - 1][0]:
                    self.assertNotEqual(moves[i][0], moves[i - 2][0])

    def test_the_ladder_gives_every_model_the_same_cubes(self):
        from cubeeval import protocol
        from cubeeval.session import make_scramble
        for level in protocol.LADDER:
            scrambles = [tuple(make_scramble(level, protocol.ladder_seed(level, attempt)))
                         for attempt in range(protocol.TRIES_PER_LEVEL)]
            self.assertEqual(len(set(scrambles)), protocol.TRIES_PER_LEVEL, f"repeated cube at level {level}")
        self.assertEqual(make_scramble(7, protocol.ladder_seed(7, 2)), make_scramble(7, protocol.ladder_seed(7, 2)))

    def test_the_scramble_is_the_same_for_the_same_seed(self):
        first, _ = new_session(length=20, seed=123)
        second, _ = new_session(length=20, seed=123)
        self.assertEqual(first.scramble, second.scramble)
        self.assertEqual(first.cube.to_string(), Cube().apply_all(first.scramble).to_string())


if __name__ == "__main__":
    unittest.main()
