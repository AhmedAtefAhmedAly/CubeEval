"""Saves attempts.

Every finished attempt, a person's or a model's, becomes one file in the runs
folder at the top of the project, in a subfolder for whoever played:

    runs/models/qwen/20261222-143005-seed7.json
    runs/people/ahmed/20261222-150210-seed7.json

A file holds everything needed to repeat the
attempt and to check its result: who played, the rules version, the scramble,
each thing the player said and did with the cube's state after it, and the
outcome.

Pictures are not stored. Each look records the camera position and the cube's
state, which is enough to draw the same picture again.
"""

import json
import re
from datetime import datetime, timezone
from pathlib import Path

from . import protocol
from .cube import Cube

RUNS_DIR = Path(__file__).parent.parent / "runs"
FORMAT = 1


def record(session, model=None, ladder=None):
    """Everything about a finished attempt, ready to be written to a file.

    ladder says which cube of which ladder this was, when it was part of one.
    """
    started = datetime.fromtimestamp(session.started or session.finished, timezone.utc)
    log = [{**entry, "image": True} if entry.get("image") else entry for entry in session.log]
    return {
        "format": FORMAT,
        "rules_version": protocol.VERSION,
        "started": started.isoformat(timespec="seconds"),
        "player": {
            "name": session.player,
            "person": session.person,
            **({"model": model.model, "url": model.url} if model else {}),
        },
        "ladder": ladder,
        "rules": {} if session.person else {
            "instructions": protocol.INSTRUCTIONS,
            "token_limit": protocol.TOKEN_LIMIT,
            # Some services refuse a fixed temperature and set their own.
            "temperature": protocol.TEMPERATURE if model is None or model.fixed_temperature else None,
        },
        "cube": {
            "seed": session.seed,
            "scramble": session.scramble,
            "start_state": Cube().apply_all(session.scramble).to_string(),
        },
        "tools": [tool.name for tool in session.tools],
        "log": log,
        "result": {**session.stats(), "final_state": session.cube.to_string(),
                   "cube_moves": session.moves, "tokens": session.tokens},
    }


def run_id(path, folder=RUNS_DIR):
    """The name a saved attempt goes by, such as models/qwen/20261222-143005-seed7."""
    return path.relative_to(folder).with_suffix("").as_posix()


def saved(folder=RUNS_DIR):
    """Every saved attempt as (id, contents), oldest first."""
    for path in sorted(folder.glob("*/*/*.json"), key=lambda path: path.name):
        yield run_id(path, folder), json.loads(path.read_text())


def save(session, model=None, ladder=None, folder=RUNS_DIR):
    """Write a finished attempt to the runs folder and return the file's path."""
    data = record(session, model, ladder)
    stamp = datetime.fromisoformat(data["started"]).strftime("%Y%m%d-%H%M%S")
    name = re.sub(r"[^a-z0-9]+", "-", session.player.lower()).strip("-") or "player"
    folder = folder / ("people" if session.person else "models") / name
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{stamp}-seed{session.seed}.json"
    path.write_text(json.dumps(data, indent=1) + "\n")
    return path


def load_all(folder=RUNS_DIR):
    """Every saved attempt, oldest first."""
    paths = sorted(folder.glob("*/*/*.json"), key=lambda path: path.name)
    return [json.loads(path.read_text()) for path in paths]


def ladders(folder=RUNS_DIR):
    """Every model's most recent ladder under the current rules: its id and its cubes in order."""
    found = {}
    for path in folder.glob("models/*/*.json"):
        data = json.loads(path.read_text())
        if not data.get("ladder") or data["rules_version"] != protocol.VERSION:
            continue
        data["id"] = path.relative_to(folder).with_suffix("").as_posix()
        found.setdefault(data["player"]["name"], {}).setdefault(data["ladder"]["id"], []).append(data)
    return {name: (max(by_id), sorted(by_id[max(by_id)], key=lambda data: data["ladder"]["cube"]))
            for name, by_id in found.items()}


def by_level(cubes):
    """Whether each cube was solved, grouped by level, in the order played."""
    levels = {}
    for data in cubes:
        levels.setdefault(data["ladder"]["level"], []).append(bool(data["result"]["solved"]))
    return levels


def finished(levels):
    """True when a ladder has nothing left to play: a level was failed outright, or the top one was solved."""
    for level in protocol.LADDER:
        tried = levels.get(level, [])
        if not any(tried):
            return len(tried) >= protocol.TRIES_PER_LEVEL
    return True


def unfinished_ladder(name, folder=RUNS_DIR):
    """The id and the cubes so far of a model's ladder if it is not finished, else (None, {})."""
    ladder_id, cubes = ladders(folder).get(name, (None, []))
    levels = by_level(cubes)
    return (ladder_id, levels) if cubes and not finished(levels) else (None, {})
