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


def cost(data, price):
    """What an attempt cost in US dollars, or None when its tokens or the model's price are not known."""
    tokens = data["result"].get("tokens")
    if not price or not tokens:
        return None
    return (tokens["in"] * price[0] + tokens["out"] * price[1]) / 1_000_000


def leaderboard(models, folder=RUNS_DIR):
    """Every model's standing on the ladder under the current rules, best first.

    models maps a model's name to what is known about it (label, size, open, price).
    Each model is judged on its most recent ladder. Models are ranked by the
    highest level they solved, then by fewer cubes needed to get there, then
    by fewer moves on the cubes they solved. Each level lists its cubes in
    the order played, so the page can show them one by one.
    """
    def average(values):
        values = [value for value in values if value is not None]
        return sum(values) / len(values) if values else None

    def rounded(value, places=1):
        return None if value is None else round(value, places)

    board = []
    for name, (_, cubes) in ladders(folder).items():
        known = models.get(name, {})
        solved = [data for data in cubes if data["result"]["solved"]]
        levels = []
        for level in sorted({data["ladder"]["level"] for data in cubes}):
            played = [data for data in cubes if data["ladder"]["level"] == level]
            won = [data for data in played if data["result"]["solved"]]
            levels.append({
                "level": level,
                "solved": len(won),
                "tried": len(played),
                "moves_when_solved": rounded(average([data["result"]["moves"] for data in won])),
                "looks": rounded(average([data["result"]["looks"] for data in played])),
                "cost": rounded(average([cost(data, known.get("price")) for data in played]), 4),
                "cubes": [{"id": data["id"], "solved": bool(data["result"]["solved"]),
                           "submitted": bool(data["result"]["submitted"])} for data in played],
            })
        board.append({
            "name": name,
            "label": known.get("label", name),
            "size": known.get("size"),
            "open": known.get("open"),
            "highest": max((data["ladder"]["level"] for data in solved), default=0),
            "solved": len(solved),
            "cubes": len(cubes),
            "finished": finished(by_level(cubes)),
            "levels": levels,
            "moves_when_solved": rounded(average([data["result"]["moves"] for data in solved])),
        })
    board.sort(key=lambda row: (-row["highest"], row["cubes"] if row["highest"] else 0,
                                row["moves_when_solved"] if row["moves_when_solved"] is not None else float("inf"),
                                row["label"]))
    return board


RUN_ID = re.compile(r"(models|people)/[a-z0-9-]+/[0-9]{8}-[0-9]{6}-seed[0-9]+")


def load(run_id, folder=RUNS_DIR):
    """One saved attempt by its id, such as models/qwen/20261222-143005-seed7. None if there is no such run."""
    if not RUN_ID.fullmatch(run_id):
        return None
    path = folder / f"{run_id}.json"
    return json.loads(path.read_text()) if path.is_file() else None


def summaries(folder=RUNS_DIR):
    """A short description of every saved attempt, newest first, for browsing."""
    found = []
    for path in sorted(folder.glob("*/*/*.json"), key=lambda path: path.name, reverse=True):
        data = json.loads(path.read_text())
        found.append({
            "id": path.relative_to(folder).with_suffix("").as_posix(),
            "player": data["player"]["name"],
            "person": data["player"]["person"],
            "started": data["started"],
            "seed": data["cube"]["seed"],
            "scramble_length": len(data["cube"]["scramble"]),
            "ladder": data.get("ladder"),
            **{key: data["result"][key] for key in ("solved", "submitted", "moves", "looks", "elapsed")},
        })
    return found
