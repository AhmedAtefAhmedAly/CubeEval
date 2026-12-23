"""Writes the site as plain files, for a host that only serves files.

The exported site has the Play, Watch and Leaderboard pages. The Watch and
Leaderboard pages read the models' cubes from the database when they are
opened, so the site does not have to be written again when a model plays.
It leaves out the Live page, which needs a model playing.

    python3 -m cubeeval export FOLDER --base /CubeEval

base is the folder the site sits in on the host, or empty for the top level.
"""

import json
import re
import shutil
from pathlib import Path

from .server import site_data

STATIC = Path(__file__).parent / "static"
ASSETS = ("site.css", "logo.svg", "shared.js", "cube.js", "game.js", "play.js", "watch.js", "leaderboard.js",
          "data.js", "board.js")


def export(folder, base=""):
    """Write the whole site into folder."""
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

    page("leaderboard.html", "leaderboard")
    page("play.html", "play")
    page("watch.html", "watch")
    (folder / "api").mkdir()
    (folder / "api" / "site.json").write_text(json.dumps(site_data()))

    # The front page sends visitors to the leaderboard.
    (folder / "index.html").write_text(
        f'<!DOCTYPE html><meta charset="utf-8"><title>CubeEval</title>'
        f'<meta http-equiv="refresh" content="0; url={base}/leaderboard/">'
        f'<a href="{base}/leaderboard/">CubeEval leaderboard</a>\n')
