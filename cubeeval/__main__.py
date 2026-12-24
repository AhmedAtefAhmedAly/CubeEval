"""CubeEval's commands.

    python3 -m cubeeval                open the site on your own computer and play
    python3 -m cubeeval run MODEL      watch a model from models.toml play one cube
    python3 -m cubeeval bench MODEL    put a model through the ladder for the leaderboard
    python3 -m cubeeval export FOLDER  write the site as plain files
    python3 -m cubeeval upload         send every model and saved ladder cube to the database
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser

from . import agent, database, protocol, runs
from .export import export
from .models import ModelError, get_model, load_models
from .server import serve

PAGE_WAIT_SECONDS = 120


def main():
    parser = argparse.ArgumentParser(prog="python3 -m cubeeval", description="Rubik's cube benchmark.")
    parser.add_argument("command", nargs="?", default="play", choices=("play", "run", "bench", "export", "upload"))
    parser.add_argument("model", nargs="?", help="for run and bench: a model name from models.toml; "
                                                 "for export: the folder to write the site into")
    parser.add_argument("--base", default="", help="for export: the folder the site sits in on its host, "
                                                   "such as /CubeEval")
    parser.add_argument("--url", default="", help="for export: the site's full public address, so search "
                                                  "engines are given a sitemap")
    parser.add_argument("--analytics", default="", help="for export: a Google tag ID, such as G-XXXXXXXXXX or GTM-XXXXXXXX")
    parser.add_argument("--length", type=int, default=20, help="for run: number of scramble turns (default 20)")
    parser.add_argument("--seed", type=int, help="for run: repeat a particular scramble")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    parser.add_argument("--tries", type=int, default=protocol.TRIES_PER_LEVEL,
                        help="for bench: stop once a level has had this many tries, to give many models a first "
                             "try before any gets its last. The ladder stays open and the same command carries on")
    parser.add_argument("--headless", action="store_true",
                        help="for run and bench: take the pictures in a browser with no window, "
                             "so nothing has to stay open on screen")
    args = parser.parse_args()

    if args.command == "play":
        return play(args)
    if args.command == "export":
        if not args.model:
            parser.error("export needs a folder, for example: python3 -m cubeeval export site")
        export(args.model, args.base, args.url, args.analytics)
        return print(f"Wrote the site to {args.model}.")
    if args.command == "upload":
        return upload()
    if not args.model:
        parser.error(f"{args.command} needs a model name, for example: python3 -m cubeeval {args.command} qwen")
    try:
        model = get_model(args.model)
    except ModelError as error:
        sys.exit(str(error))
    (run if args.command == "run" else bench)(args, model)


def start(args, player=None):
    server, app = serve(args.port, player, args.length, args.seed)
    url = f"http://127.0.0.1:{args.port}/{'live' if player else 'play'}"
    print(f"Open {url}")
    if player and args.headless:
        open_without_a_window(url)
    elif not args.no_browser:
        webbrowser.open(url)
    return server, app


def open_without_a_window(url):
    """Open the page in a Chrome that has no window. A page in a hidden or
    minimised window stops drawing, and then no picture can be taken; a
    windowless browser has no such problem. It closes when this program ends."""
    chrome = next((path for name in ("google-chrome", "chromium", "chromium-browser")
                   if (path := shutil.which(name))), None)
    if chrome is None:
        sys.exit("--headless needs Google Chrome or Chromium, and neither was found.")
    profile = tempfile.mkdtemp(prefix="cubeeval-browser-")
    browser = subprocess.Popen(
        [chrome, "--headless=new", "--no-first-run", "--disable-extensions", f"--user-data-dir={profile}",
         "--enable-unsafe-swiftshader", "--use-angle=swiftshader", "--ignore-gpu-blocklist",
         "--remote-debugging-port=0", "--window-size=900,700", url],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    import atexit
    atexit.register(lambda: (browser.terminate(), shutil.rmtree(profile, ignore_errors=True)))


def play(args):
    server, _ = start(args)
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()


def start_for_model(args, model):
    """Start the site for a model's attempts and wait until the page can take pictures."""
    server, app = start(args, player=model.name)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    # The model's pictures are taken from the page, so nothing starts until
    # the page has drawn the cube and shown it can take a picture.
    print("Waiting for the cube page to open in a browser...")
    if not app.ready.wait(PAGE_WAIT_SECONDS):
        sys.exit(f"No browser had the cube page ready within {PAGE_WAIT_SECONDS} seconds.")
    return app


def describe(result):
    outcome = "solved" if result["solved"] else "not solved"
    how = "" if result["submitted"] else ", no submit"
    return f"{outcome}{how}. {result['moves']} moves, {result['looks']} looks, {result['elapsed']} seconds"


def tokens(session):
    return f"{session.tokens['in']} tokens in, {session.tokens['out']} out"


def keep_open():
    print("The page stays open. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print()


def upload():
    """Send every model and every saved ladder cube to the database."""
    try:
        database.send_models(load_models())
        sent = sum(database.send_run(run_id, data) for run_id, data in runs.saved())
    except database.DatabaseError as error:
        sys.exit(str(error))
    print(f"Sent {len(load_models())} models and {sent} ladder cubes to the database.")


def send(path):
    """Send a cube that was just saved to the database, so the site shows it at once.

    The file is the record, so a failure here loses nothing: upload sends it later.
    """
    if not database.can_write():
        return
    try:
        database.send_run(runs.run_id(path), json.loads(path.read_text()))
    except database.DatabaseError as error:
        print(f"Saved, but not sent to the database: {error}")


def run(args, model):
    app = start_for_model(args, model)
    session = app.session
    print(f"{model.name} is playing seed {session.seed} (rules version {protocol.VERSION}). Watch it in the browser.")
    try:
        result = agent.play(session, model)
    except KeyboardInterrupt:
        sys.exit("\nStopped. Nothing was saved.")
    if session.fault:
        sys.exit(f"The attempt did not take place, so nothing was saved: {session.fault}")
    print(f"Finished: {describe(result)}. {tokens(session)}.")
    print(f"Saved to {runs.save(session, model)}")
    if not args.headless:
        keep_open()


def bench(args, model):
    """Put a model through the ladder, carrying on from where an unfinished ladder stopped."""
    ladder, played = runs.unfinished_ladder(model.name)
    args.length, args.seed = protocol.LADDER[0], protocol.ladder_seed(protocol.LADDER[0], 0)
    app = start_for_model(args, model)
    if played:
        print(f"{model.name} carries on its ladder: {sum(map(len, played.values()))} cubes already played.")
    else:
        ladder = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
        print(f"{model.name} starts the ladder: levels {', '.join(map(str, protocol.LADDER))} turns, "
              f"up to {protocol.TRIES_PER_LEVEL} cubes at each (rules version {protocol.VERSION}).")

    # Count on from the last cube played, so a number is never used twice.
    number = max((data["ladder"]["cube"] for data in runs.ladders().get(model.name, (None, []))[1]), default=0)
    highest = 0
    try:
        for level in protocol.LADDER:
            tried = list(played.get(level, []))    # True or False for each cube already played at this level
            while not any(tried) and len(tried) < min(args.tries, protocol.TRIES_PER_LEVEL):
                number += 1
                session = app.new_session(level, protocol.ladder_seed(level, len(tried)))
                result = agent.play(session, model)
                if session.fault:
                    sys.exit(f"Cube {number} did not take place, so the ladder stopped: {session.fault}")
                send(runs.save(session, model, ladder={"id": ladder, "cube": number, "level": level,
                                                       "attempt": len(tried) + 1}))
                tried.append(bool(result["solved"]))
                print(f"Cube {number}, {level}-turn, try {len(tried)} of {protocol.TRIES_PER_LEVEL}: "
                      f"{describe(result)}. {tokens(session)}.")
            if not any(tried):
                break
            highest = level
    except KeyboardInterrupt:
        sys.exit("\nStopped. The cubes finished so far are saved; run the same command to carry on.")
    reached = f"Highest level solved: {f'{highest}-turn' if highest else 'none'}."
    if runs.unfinished_ladder(model.name)[0]:
        print(f"Paused with tries left, as asked with --tries. {reached} The same command carries on.")
    else:
        print(f"Ladder finished. {reached}")
    if not args.headless:
        keep_open()


if __name__ == "__main__":
    main()
