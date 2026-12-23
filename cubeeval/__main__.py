"""CubeEval's commands.

    python3 -m cubeeval                open the site on your own computer and play
    python3 -m cubeeval run MODEL      watch a model from models.toml play one cube
    python3 -m cubeeval bench MODEL    put a model through the ladder for the leaderboard
    python3 -m cubeeval export FOLDER  write the Watch and Leaderboard pages as plain files
"""

import argparse
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser

from . import agent, protocol, runs
from .export import export
from .models import ModelError, get_model
from .server import serve

PAGE_WAIT_SECONDS = 120


def main():
    parser = argparse.ArgumentParser(prog="python3 -m cubeeval", description="Rubik's cube benchmark.")
    parser.add_argument("command", nargs="?", default="play", choices=("play", "run", "bench", "export"))
    parser.add_argument("model", nargs="?", help="for run and bench: a model name from models.toml; "
                                                 "for export: the folder to write the site into")
    parser.add_argument("--base", default="", help="for export: the folder the site sits in on its host, "
                                                   "such as /CubeEval")
    parser.add_argument("--length", type=int, default=20, help="for run: number of scramble turns (default 20)")
    parser.add_argument("--seed", type=int, help="for run: repeat a particular scramble")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    parser.add_argument("--token-guard", type=int,
                        help="for run and bench: halt an attempt that uses more tokens than this, to protect "
                             "a budget. A halted attempt is not scored")
    parser.add_argument("--headless", action="store_true",
                        help="for run and bench: take the pictures in a browser with no window, "
                             "so nothing has to stay open on screen")
    args = parser.parse_args()

    if args.command == "play":
        return play(args)
    if args.command == "export":
        if not args.model:
            parser.error("export needs a folder, for example: python3 -m cubeeval export site")
        count = export(args.model, args.base)
        return print(f"Wrote the site to {args.model} with {count} model runs.")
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


def run(args, model):
    app = start_for_model(args, model)
    session = app.session
    print(f"{model.name} is playing seed {session.seed} (rules version {protocol.VERSION}). Watch it in the browser.")
    try:
        result = agent.play(session, model, token_guard=args.token_guard)
    except KeyboardInterrupt:
        sys.exit("\nStopped. Nothing was saved.")
    if session.fault:
        sys.exit(f"The attempt did not take place, so nothing was saved: {session.fault}")
    print(f"Finished: {describe(result)}. {tokens(session)}.")
    print(f"Saved to {runs.save(session, model)}")
    if not args.headless:
        keep_open()


def bench(args, model):
    """Put a model through the ladder: a fixed number of cubes, harder each time it solves one."""
    args.length, args.seed = protocol.LADDER[0], protocol.ladder_seed(protocol.LADDER[0], 0)
    app = start_for_model(args, model)
    ladder = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    print(f"{model.name} starts the ladder: {protocol.LADDER_RUNS} cubes, levels "
          f"{', '.join(map(str, protocol.LADDER))} turns (rules version {protocol.VERSION}).")

    step = 0                               # where the model stands on the ladder
    attempts = [0] * len(protocol.LADDER)  # cubes tried so far at each level
    highest = 0
    try:
        for number in range(1, protocol.LADDER_RUNS + 1):
            level = protocol.LADDER[step]
            session = app.new_session(level, protocol.ladder_seed(level, attempts[step]))
            attempts[step] += 1
            result = agent.play(session, model, token_guard=args.token_guard)
            if session.fault:
                sys.exit(f"Cube {number} did not take place, so the ladder stopped: {session.fault}")
            runs.save(session, model, ladder={"id": ladder, "cube": number, "level": level})
            print(f"Cube {number} of {protocol.LADDER_RUNS}, {level}-turn: {describe(result)}. {tokens(session)}.")
            if result["solved"]:
                highest = max(highest, level)
                step = min(step + 1, len(protocol.LADDER) - 1)
    except KeyboardInterrupt:
        sys.exit("\nStopped. The cubes finished so far are saved; the ladder is incomplete.")
    print(f"Ladder finished. Highest level solved: {f'{highest}-turn' if highest else 'none'}.")
    if not args.headless:
        keep_open()


if __name__ == "__main__":
    main()
