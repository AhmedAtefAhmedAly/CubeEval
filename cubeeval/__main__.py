"""Open a scrambled cube in the browser and play it with the four tools.

    python3 -m cubeeval
"""

import argparse
import webbrowser

from .server import serve


def main():
    parser = argparse.ArgumentParser(description="Play a scrambled Rubik's cube in the browser.")
    parser.add_argument("--length", type=int, default=20, help="number of scramble turns (default 20)")
    parser.add_argument("--seed", type=int, help="repeat a particular scramble")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    args = parser.parse_args()

    server, app = serve(args.port, args.length, args.seed)
    url = f"http://127.0.0.1:{args.port}/play"
    print(f"Cube ready at {url}  (scramble seed {app.session.seed}). Press Ctrl+C to stop.")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
