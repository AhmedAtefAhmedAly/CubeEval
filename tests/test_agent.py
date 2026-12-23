"""Checks the loop that lets a model play, using written-out model replies.

No model is contacted. Each test hands the loop a fixed list of replies in the
shape a model server sends, and checks what the loop did with them.
"""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cubeeval import agent, protocol  # noqa: E402
from cubeeval.cube import inverse  # noqa: E402
from cubeeval.models import (Model, ModelError, from_responses, get_model, load_models,  # noqa: E402
                             refusal, to_responses)
from cubeeval.session import Session  # noqa: E402

MODEL = Model(name="test", url="http://unused", model="unused")


def call(name, arguments, id="c1"):
    return {"id": id, "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}


def replies(*messages):
    """A stand-in for the model: returns the given replies in order and keeps what it was sent."""
    queue = list(messages)
    seen = []

    def ask(model, conversation, tools, temperature):
        seen.append({"messages": [dict(m) for m in conversation], "tools": tools, "temperature": temperature})
        return queue.pop(0)

    ask.seen = seen
    return ask


def new_session():
    return Session(renderer=None, publish=lambda event: None, length=3, seed=7)


class LoopTests(unittest.TestCase):
    def test_a_model_that_undoes_the_scramble_and_submits_solves_it(self):
        session = new_session()
        undo = [inverse(m) for m in reversed(session.scramble)]
        ask = replies(
            {"content": "I will undo the scramble.", "tool_calls": [call("turn", {"moves": undo})]},
            {"content": None, "tool_calls": [call("submit", {}, id="c2")]},
        )
        result = agent.play(session, MODEL, ask=ask)
        self.assertTrue(result["solved"])
        self.assertTrue(result["submitted"])
        self.assertEqual(result["moves"], 3)
        self.assertEqual([e["kind"] for e in session.log], ["say", "call", "call"])

    def test_an_attempt_past_the_token_limit_ends_as_not_solved(self):
        session = new_session()
        ask = replies(
            {"content": "", "tool_calls": [call("turn", {"moves": ["R"]})], "usage": {"in": 60, "out": 10}},
            {"content": "", "tool_calls": [call("turn", {"moves": ["R"]}, id="c2")], "usage": {"in": 60, "out": 10}},
            {"content": "", "tool_calls": [call("submit", {}, id="c3")]},
        )
        result = agent.play(session, MODEL, ask=ask, token_limit=100)
        self.assertEqual(len(ask.seen), 2)
        self.assertEqual((result["finished"], result["submitted"], result["solved"], result["moves"]), (True, False, False, 1))
        self.assertIsNone(session.fault)
        self.assertEqual(session.log[-1]["kind"], "stop")
        self.assertIn("past the limit of 100", session.log[-1]["text"])

    def test_the_model_is_sent_the_instruction_the_tools_and_the_fixed_temperature(self):
        ask = replies({"content": "", "tool_calls": [call("submit", {})]})
        agent.play(new_session(), MODEL, ask=ask)
        first = ask.seen[0]
        self.assertEqual(first["messages"], [{"role": "user", "content": protocol.INSTRUCTIONS}])
        self.assertEqual([t["function"]["name"] for t in first["tools"]],
                         ["look", "rotate_view", "turn", "submit"])
        self.assertEqual(first["temperature"], protocol.TEMPERATURE)

    def test_each_tool_result_goes_back_to_the_model_with_its_call_id(self):
        ask = replies(
            {"content": "", "tool_calls": [call("turn", {"moves": ["R"]}, id="abc")]},
            {"content": "", "tool_calls": [call("submit", {}, id="def")]},
        )
        agent.play(new_session(), MODEL, ask=ask)
        sent_back = ask.seen[1]["messages"][-1]
        self.assertEqual(sent_back["role"], "tool")
        self.assertEqual(sent_back["tool_call_id"], "abc")
        self.assertIn("Turned R", sent_back["content"])

    def test_a_reply_with_no_tool_call_ends_the_attempt_unsubmitted(self):
        session = new_session()
        result = agent.play(session, MODEL, ask=replies({"content": "I give up."}))
        self.assertTrue(result["finished"])
        self.assertFalse(result["submitted"])
        self.assertFalse(result["solved"])
        self.assertEqual(session.log[-1]["kind"], "stop")

    def test_a_bad_tool_call_is_reported_to_the_model_and_the_attempt_goes_on(self):
        session = new_session()
        broken = {"id": "x", "type": "function", "function": {"name": "turn", "arguments": "{not json"}}
        ask = replies(
            {"content": "", "tool_calls": [broken]},
            {"content": "", "tool_calls": [call("turn", {"moves": ["Q"]}, id="y")]},
            {"content": "", "tool_calls": [call("submit", {}, id="z")]},
        )
        result = agent.play(session, MODEL, ask=ask)
        self.assertEqual([e["ok"] for e in session.log], [False, False, True])
        self.assertEqual(result["moves"], 0)
        self.assertIn("could not be read", ask.seen[1]["messages"][-1]["content"])

    def test_reasoning_is_recorded_separately_from_the_answer(self):
        session = new_session()
        ask = replies({"content": "Done.", "reasoning_content": "Thinking it over.",
                       "tool_calls": [call("submit", {})]})
        agent.play(session, MODEL, ask=ask)
        self.assertEqual([(e["kind"], e["text"]) for e in session.log[:2]],
                         [("thinking", "Thinking it over."), ("say", "Done.")])

    def test_reasoning_left_inside_the_reply_is_separated_out(self):
        session = new_session()
        ask = replies({"content": "<think>The top looks wrong.</think>\n\nI will turn it.",
                       "tool_calls": [call("turn", {"moves": ["U"]})]},
                      {"content": "Still thinking.</think>", "tool_calls": [call("submit", {}, id="c2")]})
        agent.play(session, MODEL, ask=ask)
        self.assertEqual([(e["kind"], e.get("text")) for e in session.log if e["kind"] != "call"],
                         [("thinking", "The top looks wrong."), ("say", "I will turn it."),
                          ("thinking", "Still thinking.")])

    def test_tokens_are_added_up_over_the_attempt(self):
        session = new_session()
        ask = replies({"content": "", "tool_calls": [call("turn", {"moves": ["R"]})], "usage": {"in": 100, "out": 7}},
                      {"content": "", "tool_calls": [call("submit", {})], "usage": {"in": 130, "out": 5}})
        agent.play(session, MODEL, ask=ask)
        self.assertEqual(session.tokens, {"in": 230, "out": 12})

    def test_there_is_no_turn_limit(self):
        session = new_session()
        many = [{"content": "", "tool_calls": [call("turn", {"moves": ["R"]})]}] * 300
        many.append({"content": "", "tool_calls": [call("submit", {})]})
        result = agent.play(session, MODEL, ask=replies(*many))
        self.assertEqual(result["moves"], 300)
        self.assertTrue(result["submitted"])

    def test_a_model_that_cannot_be_reached_ends_the_attempt_with_the_reason(self):
        def ask(model, conversation, tools, temperature):
            raise ModelError("Could not reach test.")
        session = new_session()
        result = agent.play(session, MODEL, ask=ask)
        self.assertFalse(result["submitted"])
        self.assertEqual(session.log[-1]["text"], "Could not reach test.")
        self.assertEqual(session.fault, "Could not reach test.")

    def test_a_service_that_fails_part_way_through_voids_the_attempt(self):
        answers = [{"content": "", "tool_calls": [call("turn", {"moves": ["R"]})]}]

        def ask(model, conversation, tools, temperature):
            if not answers:
                raise ModelError("The service is busy.", unavailable=True)
            return answers.pop(0)
        session = new_session()
        agent.play(session, MODEL, ask=ask)
        self.assertEqual(session.fault, "The service is busy.")

    def test_a_model_that_fails_part_way_through_still_made_a_real_attempt(self):
        answers = [{"content": "", "tool_calls": [call("turn", {"moves": ["R"]})]}]

        def ask(model, conversation, tools, temperature):
            if not answers:
                raise ModelError("The conversation is too long.")
            return answers.pop(0)
        session = new_session()
        result = agent.play(session, MODEL, ask=ask)
        self.assertIsNone(session.fault)
        self.assertEqual(result["moves"], 1)
        self.assertTrue(result["finished"])


class ResponsesFormatTests(unittest.TestCase):
    """OpenAI's responses format, checked against the shapes in its documentation."""
    model = Model(name="r", url="https://x/v1", model="some-model", api="responses")
    answer = {"output": [
        {"id": "rs_1", "type": "reasoning", "summary": [{"type": "summary_text", "text": "The top is mixed."}]},
        {"id": "msg_1", "type": "message", "role": "assistant",
         "content": [{"type": "output_text", "text": "I will look first."}]},
        {"id": "fc_1", "call_id": "call_9", "type": "function_call", "name": "look", "arguments": "{}"},
    ], "usage": {"input_tokens": 75, "output_tokens": 1186}}

    def test_an_answer_becomes_an_ordinary_reply(self):
        reply = from_responses(self.answer, self.model)
        self.assertEqual(reply["reasoning"], "The top is mixed.")
        self.assertEqual(reply["content"], "I will look first.")
        self.assertEqual(reply["tool_calls"], [{"id": "call_9", "type": "function",
                                                "function": {"name": "look", "arguments": "{}"}}])
        self.assertEqual(reply["usage"], {"in": 75, "out": 1186})

    def test_a_conversation_is_rewritten_with_the_models_own_items_passed_back(self):
        tools = [{"type": "function", "function": {"name": "look", "description": "d", "parameters": {"type": "object"}}}]
        messages = [
            {"role": "user", "content": "Solve it."},
            {"role": "assistant", "content": "", "tool_calls": [], "raw": self.answer["output"]},
            {"role": "tool", "tool_call_id": "call_9", "content": "Picture of the cube."},
            {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64,AAA"}}]},
        ]
        body = to_responses(self.model, messages, tools)
        self.assertEqual(body["tools"], [{"type": "function", "name": "look", "description": "d",
                                          "parameters": {"type": "object"}}])
        self.assertNotIn("temperature", body)
        self.assertEqual(body["input"][0], {"role": "user", "content": [{"type": "input_text", "text": "Solve it."}]})
        self.assertEqual(body["input"][1:4], self.answer["output"])
        self.assertEqual(body["input"][4], {"type": "function_call_output", "call_id": "call_9",
                                            "output": "Picture of the cube."})
        self.assertEqual(body["input"][5], {"role": "user", "content": [
            {"type": "input_image", "image_url": "data:image/png;base64,AAA"}]})

    def test_the_loop_keeps_the_models_items_for_the_next_request(self):
        session = new_session()
        first = from_responses(self.answer, self.model) | {"tool_calls": [call("turn", {"moves": ["R"]}, id="call_9")]}
        ask = replies(first, {"content": "", "tool_calls": [call("submit", {}, id="c2")]})
        agent.play(session, MODEL, ask=ask)
        self.assertEqual(ask.seen[1]["messages"][1]["raw"], self.answer["output"])


class RefusalTests(unittest.TestCase):
    def test_only_the_services_message_is_kept(self):
        body = json.dumps({"error": {"message": "Provider returned error", "code": 400, "metadata": {
            "raw": json.dumps({"object": "error", "message": "Too many images."}), "provider_name": "X"}},
            "user_id": "user_secret"})
        self.assertEqual(refusal(body), "Provider returned error Too many images.")
        self.assertNotIn("user_secret", refusal(body))

    def test_an_answer_that_cannot_be_read_gives_no_details(self):
        for body in ("error code: 520", "", "[]", json.dumps({"user_id": "user_secret"})):
            self.assertEqual(refusal(body), "The service gave no readable reason.", body)


class ModelListTests(unittest.TestCase):
    def test_the_model_list_has_the_local_qwen(self):
        qwen = load_models()["qwen"]
        self.assertTrue(qwen.url.startswith("http://127.0.0.1"))
        self.assertIsNone(qwen.key_env)

    def test_a_model_describes_itself_for_the_website(self):
        self.assertEqual(load_models()["qwen"].describe(),
                         {"label": "Qwen3-VL 8B", "size": 8, "open": True, "price": None,
                          "model": "Qwen/Qwen3-VL-8B-Instruct-FP8"})
        hosted = Model(name="x", url="https://openrouter.ai/api/v1", model="some/model")
        self.assertEqual(hosted.describe(), {"label": "x", "size": None, "open": False, "price": None, "model": "some/model"})

    def test_an_unknown_model_is_refused_with_the_names_that_exist(self):
        with self.assertRaises(ModelError) as raised:
            get_model("nosuch")
        self.assertIn("qwen", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
