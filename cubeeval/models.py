"""Talks to a model.

Most models are reached through an OpenAI-compatible chat server: a local
one such as vLLM, or a hosted one such as OpenRouter. OpenAI's own reasoning
models need its newer "responses" format to reason and call tools together,
so that format is spoken too. Which models exist, and which format each
uses, is listed in models.toml at the top of the project.

Whatever the format, the rest of the program sees the same thing: a list of
chat messages goes in, and one reply message comes out.
"""

import json
import os
import time
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

MODELS_FILE = Path(__file__).parent.parent / "models.toml"
REPLY_WAIT_SECONDS = 600
# A busy or rate-limited server is asked again after each of these waits.
RETRY_WAITS = (5, 15, 30, 60)
BUSY = (429, 500, 502, 503, 504, 529)
UNPAID = (402,)   # the account behind the key is short of credit: no fault of the model
UNPAID_WAIT_SECONDS = 120   # credit held for other requests in progress comes back when they end


class ModelError(Exception):
    """The model could not be reached, or its reply could not be used.

    unavailable is True when the fault lies with the service and not with the
    model: it could not be reached, or stayed busy through every retry.
    """

    def __init__(self, message, unavailable=False):
        super().__init__(message)
        self.unavailable = unavailable


@dataclass(frozen=True)
class Model:
    name: str
    url: str
    model: str
    key_env: str | None = None
    label: str | None = None
    size: float | None = None    # billions of parameters, when published
    api: str = "chat"            # "chat", or "responses" for OpenAI's reasoning models
    temperature: bool = True     # False for services that refuse a fixed temperature
    open: bool = False           # True when the weights are published
    price: tuple | None = None   # US dollars per million tokens: (in, out)
    logo: str | None = None      # the maker's logo, an icon name from the lobe-icons set

    @property
    def fixed_temperature(self):
        """True when the rules' temperature is actually sent to this model."""
        return self.temperature and self.api == "chat"

    @property
    def local(self):
        """True when the model runs on this machine."""
        return "//127.0.0.1" in self.url or "//localhost" in self.url

    def describe(self):
        """What the website shows about this model."""
        return {"label": self.label or self.name, "size": self.size, "open": self.open,
                "price": self.price, "model": self.model}


def load_models(path=MODELS_FILE):
    """Every model in models.toml, by name."""
    with open(path, "rb") as file:
        sections = tomllib.load(file)
    models = {}
    for name, fields in sections.items():
        missing = [key for key in ("url", "model") if key not in fields]
        if missing:
            raise ModelError(f"{name} in {path.name} is missing: {', '.join(missing)}.")
        models[name] = Model(name=name, url=fields["url"].rstrip("/"), model=fields["model"],
                             key_env=fields.get("key_env"), label=fields.get("label"),
                             size=fields.get("size"), api=fields.get("api", "chat"),
                             temperature=fields.get("temperature", True), open=fields.get("open", False),
                             price=tuple(fields["price"]) if "price" in fields else None,
                             logo=fields.get("logo"))
        if models[name].api not in ("chat", "responses"):
            raise ModelError(f"{name} in {path.name} has an unknown api: {models[name].api}.")
    return models


def get_model(name, path=MODELS_FILE):
    models = load_models(path)
    if name not in models:
        raise ModelError(f"No model called {name} in {path.name}. It lists: {', '.join(models)}.")
    return models[name]


def refusal(body):
    """The reason a service gave for refusing a request, in its own words and nothing else.

    A service's answer can carry details of the account that asked, which do
    not belong in a saved attempt. Only its message is kept.
    """
    try:
        error = json.loads(body).get("error")
    except (ValueError, AttributeError):
        return "The service gave no readable reason."
    if isinstance(error, str):
        return error[:300]
    if not isinstance(error, dict):
        return "The service gave no readable reason."
    said = [str(error.get("message") or "")]
    try:   # a hosting service passes on what the model's own maker said
        inner = json.loads((error.get("metadata") or {}).get("raw") or "")
        inner = inner.get("error", inner) if isinstance(inner, dict) else {}
        said.append(str(inner.get("message") or "") if isinstance(inner, dict) else str(inner))
    except (ValueError, AttributeError, TypeError):
        pass
    return " ".join(part for part in said if part)[:300] or "The service gave no readable reason."


def send(model, url, body, headers):
    """Post one request and return the server's JSON answer, waiting out a busy server."""
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers)
    for wait in (*RETRY_WAITS, None):
        try:
            with urllib.request.urlopen(request, timeout=REPLY_WAIT_SECONDS) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            detail = refusal(error.read().decode(errors="replace"))
            busy = error.code >= 500 or error.code in BUSY
            if (busy or error.code in UNPAID) and wait is not None:
                time.sleep(UNPAID_WAIT_SECONDS if error.code in UNPAID else wait)
                continue
            raise ModelError(f"{model.name} refused the request ({error.code}): {detail}",
                             unavailable=busy or error.code in UNPAID) from error
        except (urllib.error.URLError, TimeoutError) as error:
            raise ModelError(f"Could not reach {model.name} at {model.url}: {error}", unavailable=True) from error
        except ValueError as error:
            raise ModelError(f"{model.name} sent a reply that is not JSON.") from error


def ask(model, messages, tools, temperature):
    """Send the conversation so far and return the model's reply message."""
    headers = {"Content-Type": "application/json"}
    if model.key_env:
        key = os.environ.get(model.key_env)
        if not key:
            raise ModelError(f"{model.name} needs an API key in the environment variable {model.key_env}.")
        headers["Authorization"] = f"Bearer {key}"
    if model.api == "responses":
        return from_responses(send(model, f"{model.url}/responses", to_responses(model, messages, tools), headers), model)
    # Anything kept for another format is left out of a chat request.
    plain = [{key: value for key, value in message.items() if key != "raw"} for message in messages]
    body = {"model": model.model, "messages": plain, "tools": tools, "stream": False}
    if model.temperature:
        body["temperature"] = temperature
    reply = send(model, f"{model.url}/chat/completions", body, headers)
    try:
        message = reply["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as error:
        raise ModelError(f"{model.name} sent a reply with no message in it.") from error
    # How many tokens this reply took in and gave out, when the server says.
    usage = reply.get("usage") or {}
    message["usage"] = {"in": usage.get("prompt_tokens") or 0, "out": usage.get("completion_tokens") or 0}
    return message


def to_responses(model, messages, tools):
    """The same conversation and tools, written the way the responses format wants them.

    No temperature is sent: reasoning models choose their own. The reply is
    not stored on the server, so each request carries the whole conversation.
    """
    items = []
    for message in messages:
        if message["role"] == "assistant":
            # What the model sent, reasoning included, goes back exactly as it came.
            items.extend(message["raw"])
        elif message["role"] == "tool":
            items.append({"type": "function_call_output", "call_id": message["tool_call_id"],
                          "output": message["content"]})
        else:
            parts = message["content"]
            if isinstance(parts, str):
                parts = [{"type": "text", "text": parts}]
            items.append({"role": "user", "content": [
                {"type": "input_image", "image_url": part["image_url"]["url"]} if part["type"] == "image_url"
                else {"type": "input_text", "text": part["text"]} for part in parts]})
    return {
        "model": model.model,
        "input": items,
        "tools": [{"type": "function", **tool["function"]} for tool in tools],
        "reasoning": {"summary": "auto"},
        "store": False,
    }


def from_responses(reply, model):
    """A responses-format answer as an ordinary reply message."""
    try:
        output = reply["output"]
    except (KeyError, TypeError) as error:
        raise ModelError(f"{model.name} sent a reply with no output in it.") from error
    thinking, said, calls = [], [], []
    for item in output:
        if item.get("type") == "reasoning":
            thinking += [part.get("text", "") for part in item.get("summary") or []]
        elif item.get("type") == "message":
            said += [part.get("text", "") for part in item.get("content") or [] if part.get("type") == "output_text"]
        elif item.get("type") == "function_call":
            calls.append({"id": item["call_id"], "type": "function",
                          "function": {"name": item["name"], "arguments": item.get("arguments") or "{}"}})
    usage = reply.get("usage") or {}
    return {
        "role": "assistant",
        "content": "\n\n".join(text for text in said if text),
        "reasoning": "\n\n".join(text for text in thinking if text),
        "tool_calls": calls,
        "raw": output,
        "usage": {"in": usage.get("input_tokens") or 0, "out": usage.get("output_tokens") or 0},
    }
