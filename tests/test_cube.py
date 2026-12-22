"""Run with: python3 -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cubeeval.cube import MOVES, ORDER, SOLVED, Cube, inverse  # noqa: E402


def face(state, letter):
    i = ORDER.index(letter) * 9
    return state[i:i + 9]


class CubeTests(unittest.TestCase):
    def test_solved_string(self):
        self.assertEqual(Cube().to_string(), SOLVED)
        self.assertTrue(Cube().is_solved())

    def test_every_face_turn_has_order_four(self):
        for f in ORDER:
            c = Cube()
            for i in range(4):
                c.apply(f)
                self.assertEqual(c.is_solved(), i == 3, f)

    def test_move_then_inverse_is_identity(self):
        for m in MOVES:
            self.assertTrue(Cube().apply(m).apply(inverse(m)).is_solved(), m)

    def test_half_turn_equals_two_quarter_turns(self):
        for f in ORDER:
            self.assertEqual(Cube().apply(f + "2").to_string(), Cube().apply(f).apply(f).to_string())

    def test_u_turn_matches_the_physical_cube(self):
        # A clockwise U brings the right face's top row to the front, the
        # front's to the left, the left's to the back and the back's to the right.
        s = Cube().apply("U").to_string()
        self.assertEqual(face(s, "U"), "W" * 9)
        self.assertEqual(face(s, "D"), "Y" * 9)
        self.assertEqual(face(s, "F"), "RRR" + "GGGGGG")
        self.assertEqual(face(s, "L"), "GGG" + "OOOOOO")
        self.assertEqual(face(s, "B"), "OOO" + "BBBBBB")
        self.assertEqual(face(s, "R"), "BBB" + "RRRRRR")

    def test_r_turn_matches_the_physical_cube(self):
        # A clockwise R carries the front's right column up onto the top face.
        s = Cube().apply("R").to_string()
        self.assertEqual(face(s, "U"), "WWGWWGWWG")
        self.assertEqual(face(s, "F"), "GGYGGYGGY")
        self.assertEqual(face(s, "D"), "YYBYYBYYB")
        self.assertEqual(face(s, "B"), "WBBWBBWBB")

    def test_f_turn_matches_the_physical_cube(self):
        # A clockwise F carries the top's bottom row onto the right face's left column.
        s = Cube().apply("F").to_string()
        self.assertEqual(face(s, "R"), "WRRWRRWRR")
        self.assertEqual(face(s, "U"), "WWWWWWOOO")
        self.assertEqual(face(s, "D"), "RRRYYYYYY")
        self.assertEqual(face(s, "L"), "OOYOOYOOY")

    def test_known_orders(self):
        # (R U R' U') has order 6; (R U) has order 105.
        c = Cube()
        for i in range(6):
            c.apply_all(["R", "U", "R'", "U'"])
        self.assertTrue(c.is_solved())
        c = Cube()
        for i in range(105):
            c.apply_all(["R", "U"])
            self.assertEqual(c.is_solved(), i == 104)

    def test_each_colour_appears_nine_times_after_scramble(self):
        s = Cube().apply_all(["R", "U2", "F'", "L", "D", "B2", "R'"]).to_string()
        for colour in "WRGYOB":
            self.assertEqual(s.count(colour), 9)


if __name__ == "__main__":
    unittest.main()
