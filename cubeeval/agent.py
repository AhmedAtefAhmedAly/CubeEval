"""Lets a model play one attempt.

The loop is the same for every model: send the conversation, carry out the
tool calls the model asks for, send back what they returned, and repeat until
the model submits or stops. There is no limit on turns.
"""

from . import models, protocol
from .tools import for_model


def split_thinking(reply):
    """A model's reasoning and what it then said, as two pieces of text.

    Some servers hand the reasoning over separately. Others leave it in the
    reply between <think> and </think>, sometimes without the opening tag.
    """
    thinking = reply.get("reasoning_content") or reply.get("reasoning") or ""
    said = reply.get("content") or ""
    if "</think>" in said:
        inside, said = said.split("</think>", 1)
        thinking = (thinking + "\n" + inside.replace("<think>", "")).strip()
    return thinking.strip(), said.strip()


def play(session, model, ask=models.ask, token_guard=None):
    """Run one attempt on the session's cube. Returns the session's final numbers.

    token_guard protects a budget. If the attempt uses more tokens than that,
    it is halted and marked as not having taken place, so it is never scored
    as a failure: the rules themselves put no limit on a model.
    """
    tools = for_model(session.tools)
    messages = [{"role": "user", "content": protocol.INSTRUCTIONS}]
    first = True

    while not session.finished:
        try:
            reply = ask(model, messages, tools, protocol.TEMPERATURE)
        except models.ModelError as error:
            # An attempt is not a result when the model never got to play, or
            # when the service failed partway. A model that is refused for its
            # own reasons partway, such as a conversation grown too long, did
            # make a real attempt.
            session.stop(str(error), fault=first or error.unavailable)
            break
        first = False
        used = reply.get("usage") or {}
        session.tokens["in"] += used.get("in", 0)
        session.tokens["out"] += used.get("out", 0)
        used = session.tokens["in"] + session.tokens["out"]
        if token_guard is not None and used > token_guard:
            session.stop(f"Halted after {used:,} tokens to protect the budget. This attempt is not a result.",
                         fault=True)
            break
        calls = reply.get("tool_calls") or []
        messages.append({"role": "assistant", "content": reply.get("content") or "",
                         **({"tool_calls": calls} if calls else {}),
                         **({"raw": reply["raw"]} if "raw" in reply else {})})

        thinking, said = split_thinking(reply)
        if thinking:
            session.say(thinking, thinking=True)
        if said:
            session.say(said)
        if not calls:
            session.stop("The model stopped without calling submit.")
            break

        pictures = []
        for call in calls:
            function = call.get("function") or {}
            entry = session.call(function.get("name"), function.get("arguments"))
            messages.append({"role": "tool", "tool_call_id": call.get("id"), "content": entry["text"]})
            if entry["image"]:
                pictures.append(entry["image"])
            if session.finished:
                break
        # A picture cannot ride inside a tool's reply on every server, so it
        # follows as the next message.
        if pictures and not session.finished:
            messages.append({"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": picture}} for picture in pictures]})

    return session.stats()
