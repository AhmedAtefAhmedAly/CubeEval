"""Talks to a model.

Every model is reached the same way, through an OpenAI-compatible server:
a local one such as vLLM, or a hosted one such as OpenRouter. Which models
exist is listed in models.toml at the top of the project.
"""

import json
import os
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

MODELS_FILE = Path(__file__).parent.parent / "models.toml"
REPLY_WAIT_SECONDS = 600


class ModelError(Exception):
    """The model could not be reached, or its reply could not be used."""


@dataclass(frozen=True)
class Model:
    name: str
    url: str
    model: str
    key_env: str | None = None
    label: str | None = None
    size: float | None = None    # billions of parameters, when published

    @property
    def local(self):
        """True when the model runs on this machine."""
        return "//127.0.0.1" in self.url or "//localhost" in self.url

    def describe(self):
        """What the website shows about this model."""
        return {"label": self.label or self.name, "size": self.size, "local": self.local, "model": self.model}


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
                             size=fields.get("size"))
    return models


def get_model(name, path=MODELS_FILE):
    models = load_models(path)
    if name not in models:
        raise ModelError(f"No model called {name} in {path.name}. It lists: {', '.join(models)}.")
    return models[name]


def ask(model, messages, tools, temperature):
    """Send the conversation so far and return the model's reply message."""
    headers = {"Content-Type": "application/json"}
    if model.key_env:
        key = os.environ.get(model.key_env)
        if not key:
            raise ModelError(f"{model.name} needs an API key in the environment variable {model.key_env}.")
        headers["Authorization"] = f"Bearer {key}"
    body = {"model": model.model, "messages": messages, "tools": tools,
            "temperature": temperature, "stream": False}
    request = urllib.request.Request(f"{model.url}/chat/completions",
                                     data=json.dumps(body).encode(), headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=REPLY_WAIT_SECONDS) as response:
            reply = json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")[:500]
        raise ModelError(f"{model.name} refused the request ({error.code}): {detail}") from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise ModelError(f"Could not reach {model.name} at {model.url}: {error}") from error
    except ValueError as error:
        raise ModelError(f"{model.name} sent a reply that is not JSON.") from error
    try:
        return reply["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as error:
        raise ModelError(f"{model.name} sent a reply with no message in it.") from error
