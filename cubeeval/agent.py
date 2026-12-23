"""Lets a model play one attempt.

The loop is the same for every model: send the conversation, carry out the
tool calls the model asks for, send back what they returned, and repeat until
the model submits or stops. There is no limit on turns.
"""

from . import models, protocol
from .tools import for_model


def play(session, model, ask=models.ask):
    """Run one attempt on the session's cube. Returns the session's final numbers."""
    tools = for_model(session.tools)
    messages = [{"role": "user", "content": protocol.INSTRUCTIONS}]
    first = True

    while not session.finished:
        try:
            reply = ask(model, messages, tools, protocol.TEMPERATURE)
        except models.ModelError as error:
            # A model that fails before its first reply never played at all.
            session.stop(str(error), fault=first)
            break
        first = False
        calls = reply.get("tool_calls") or []
        messages.append({"role": "assistant", "content": reply.get("content") or "",
                         **({"tool_calls": calls} if calls else {})})

        thinking = reply.get("reasoning_content") or reply.get("reasoning")
        if thinking:
            session.say(thinking, thinking=True)
        if reply.get("content"):
            session.say(reply["content"])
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
