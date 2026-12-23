"""Writes the site as plain files, for a host that only serves files.

The exported site has the Play, Watch and Leaderboard pages and every saved
model run. It leaves out the Live page, which needs a model playing.

    python3 -m cubeeval export FOLDER --base /CubeEval

base is the folder the site sits in on the host, or empty for the top level.
"""

import json
import re
import shutil
from pathlib import Path

from . import models, protocol, runs
from .server import site_data

STATIC = Path(__file__).parent / "static"
ASSETS = ("site.css", "logo.svg", "shared.js", "cube.js", "game.js", "play.js", "watch.js", "leaderboard.js")


def export(folder, base=""):
    """Write the whole site into folder. Returns the number of runs included."""
    folder = Path(folder)
    base = "/" + base.strip("/") if base.strip("/") else ""
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    for asset in ASSETS:
        shutil.copy(STATIC / asset, folder / asset)

    def page(source, *where):
        """Write one page, pointing its links at the folder the site sits in."""
        html = (STATIC / source).read_text()
        html = re.sub(r'(href|src)="/', rf'\1="{base}/', html)
        target = folder.joinpath(*where)
        target.mkdir(parents=True, exist_ok=True)
        (target / "index.html").write_text(html)

    def data(content, *where):
        target = folder.joinpath("api", *where)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(content))

    listed = {name: model.describe() for name, model in models.load_models().items()}
    summaries = [run for run in runs.summaries() if not run["person"]]
    data({"runs": summaries, "models": listed}, "runs.json")
    data({"rules_version": protocol.VERSION, "ladder": protocol.LADDER, "tries": protocol.TRIES_PER_LEVEL,
          "models": runs.leaderboard(listed), "as_text": runs.text_reference()}, "leaderboard.json")

    page("leaderboard.html", "leaderboard")
    page("play.html", "play")
    data(site_data(), "site.json")
    page("watch.html", "watch")
    for run in summaries:
        _, model, name = run["id"].split("/")
        data(runs.load(run["id"]), "runs", "models", model, f"{name}.json")
        page("watch.html", "watch", model)
        page("watch.html", "watch", model, name)

    # The front page sends visitors to the leaderboard.
    (folder / "index.html").write_text(
        f'<!DOCTYPE html><meta charset="utf-8"><title>CubeEval</title>'
        f'<meta http-equiv="refresh" content="0; url={base}/leaderboard/">'
        f'<a href="{base}/leaderboard/">CubeEval leaderboard</a>\n')
    return len(summaries)
