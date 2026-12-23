"""Checks that the web page and a model are given the same tools."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cubeeval.cube import MOVES  # noqa: E402
from cubeeval.session import Session  # noqa: E402
from cubeeval.protocol import INSTRUCTIONS  # noqa: E402
from cubeeval.tools import TOOLS, for_model, for_web, tools_for  # noqa: E402


class ToolListTests(unittest.TestCase):
    def test_a_model_gets_every_tool(self):
        self.assertEqual([t.name for t in tools_for(person=False)],
                         ["look", "rotate_view", "turn", "submit"])

    def test_a_person_gets_every_tool_except_look(self):
        self.assertEqual([t.name for t in tools_for(person=True)],
                         ["rotate_view", "turn", "submit"])

    def test_web_and_model_describe_the_same_tools_in_the_same_words(self):
        web = for_web(TOOLS)
        model = [d["function"] for d in for_model(TOOLS)]
        self.assertEqual([t["name"] for t in web], [f["name"] for f in model])
        self.assertEqual([t["description"] for t in web], [f["description"] for f in model])
        for tool, function in zip(web, model):
            self.assertEqual([p["name"] for p in tool["parameters"]],
                             list(function["parameters"]["properties"]))

    def test_model_definitions_list_the_accepted_values(self):
        by_name = {d["function"]["name"]: d["function"]["parameters"] for d in for_model(TOOLS)}
        self.assertEqual(by_name["rotate_view"]["properties"]["direction"]["enum"],
                         ["left", "right", "up", "down"])
        moves = by_name["turn"]["properties"]["moves"]
        self.assertEqual(moves["type"], "array")
        self.assertEqual(moves["items"]["enum"], MOVES)
        self.assertEqual(by_name["turn"]["required"], ["moves"])
        self.assertEqual(by_name["look"]["properties"], {})

    def test_the_instructions_say_nothing_about_scoring(self):
        self.assertIn("submit", INSTRUCTIONS)
        for word in ("look", "count", "score", "fewer", "moves"):
            self.assertNotIn(word, INSTRUCTIONS.lower())

    def test_every_tool_has_a_description_and_an_example_that_starts_with_its_name(self):
        for tool in TOOLS:
            self.assertTrue(tool.description)
            self.assertTrue(tool.example.startswith(tool.name), tool.name)


class ArgumentTests(unittest.TestCase):
    def setUp(self):
        self.session = Session(renderer=None, publish=lambda event: None, length=3, seed=7)

    def test_a_missing_argument_is_refused_with_an_example(self):
        entry = self.session.call("rotate_view", {})
        self.assertFalse(entry["ok"])
        self.assertIn("Example: rotate_view left", entry["text"])

    def test_a_wrong_value_is_refused_and_nothing_changes(self):
        before = self.session.camera()
        entry = self.session.call("rotate_view", {"direction": "sideways"})
        self.assertFalse(entry["ok"])
        self.assertIn("sideways", entry["text"])
        self.assertEqual(self.session.camera(), before)

    def test_an_argument_the_tool_does_not_take_is_refused(self):
        entry = self.session.call("submit", {"moves": ["R"]})
        self.assertFalse(entry["ok"])
        self.assertIsNone(self.session.finished)

    def test_capitals_do_not_matter(self):
        entry = self.session.call("TURN", {"moves": ["r", "u'", "f2"]})
        self.assertTrue(entry["ok"])
        self.assertEqual(entry["tool"], "turn")
        self.assertEqual(entry["applied"], ["R", "U'", "F2"])
        self.assertTrue(self.session.call("Rotate_View", {"direction": "LEFT"})["ok"])

    def test_an_empty_list_of_moves_is_refused(self):
        self.assertFalse(self.session.call("turn", {"moves": []})["ok"])


if __name__ == "__main__":
    unittest.main()
