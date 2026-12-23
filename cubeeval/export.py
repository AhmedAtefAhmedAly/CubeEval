"""Writes the site as plain files, for a host that only serves files.

The exported site has the Play, Watch and Leaderboard pages. The Watch and
Leaderboard pages read the models' cubes from the database when they are
opened, so the site does not have to be written again when a model plays.
It leaves out the Live page, which needs a model playing.

    python3 -m cubeeval export FOLDER --base /CubeEval --url https://example.org/CubeEval

base is the folder the site sits in on the host, or empty for the top level.
url is the site's full public address. With it, every page names its own
address, and a sitemap and robots.txt are written so search engines can find
the pages. analytics is a Google tag ID, such as G-XXXXXXXXXX or
GTM-XXXXXXXX; with it, every page reports its visits.
"""

import json
import re
import shutil
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from .server import site_data

STATIC = Path(__file__).parent / "static"
ASSETS = ("site.css", "logo.svg", "shared.js", "cube.js", "game.js", "play.js", "watch.js", "leaderboard.js",
          "data.js", "board.js")


# The Google tag, as Google gives it, for each kind of ID.
ANALYTICS = {
    "G": """<script async src="https://www.googletagmanager.com/gtag/js?id={id}"></script>
<script>window.dataLayer = window.dataLayer || []; function gtag(){{dataLayer.push(arguments);}}
gtag("js", new Date()); gtag("config", "{id}");</script>
""",
    "GTM": """<script async src="https://www.googletagmanager.com/gtm.js?id={id}"></script>
<script>window.dataLayer = window.dataLayer || []; function gtag(){{dataLayer.push(arguments);}}
gtag("js", new Date());</script>
""",
}


def export(folder, base="", url="", analytics=""):
    """Write the whole site into folder."""
    folder = Path(folder)
    base = "/" + base.strip("/") if base.strip("/") else ""
    host = urlsplit(url)
    url = urlunsplit(host._replace(netloc=host.netloc.lower())).rstrip("/")   # a host is written in small letters
    if analytics and not re.fullmatch(r"(G|GTM)-[A-Z0-9]+", analytics):
        raise ValueError(f"Not a Google tag ID: {analytics}")
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    for asset in ASSETS:
        shutil.copy(STATIC / asset, folder / asset)

    def page(source, *where, address=None):
        """Write one page, pointing its links at the folder the site sits in.

        address is where the page lives on the public site, when that differs from where it is written.
        """
        html = (STATIC / source).read_text()
        html = re.sub(r'(href|src)="/', rf'\1="{base}/', html)
        extra = ""
        if url:
            own = f"{url}/{address if address is not None else '/'.join(where)}/".replace("//", "/").replace(":/", "://")
            extra += f'<link rel="canonical" href="{own}">\n<meta property="og:url" content="{own}">\n'
        html = html.replace("</head>", extra + "</head>", 1)
        if analytics:   # Google asks for its tag straight after <head>
            html = html.replace("<head>\n", "<head>\n" + ANALYTICS[analytics.split("-")[0]].format(id=analytics), 1)
        target = folder.joinpath(*where)
        target.mkdir(parents=True, exist_ok=True)
        (target / "index.html").write_text(html)

    page("leaderboard.html", "leaderboard")
    page("play.html", "play")
    page("watch.html", "watch")
    (folder / "api").mkdir()
    (folder / "api" / "site.json").write_text(json.dumps(site_data()))

    # The front page is the leaderboard itself, so a visitor and a search engine land on content.
    page("leaderboard.html", address="leaderboard")
    if url:
        pages = [f"{url}/{name}/" for name in ("leaderboard", "play", "watch")]
        (folder / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"  <url><loc>{address}</loc></url>\n" for address in pages) + "</urlset>\n")
        (folder / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {url}/sitemap.xml\n")
