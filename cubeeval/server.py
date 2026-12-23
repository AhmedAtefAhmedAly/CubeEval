"""Local web server for the live cube page.

The page shows the cube and the list of tool calls as they happen. Pictures
for the look tool are taken from that same page, so what a person watches is
exactly what the player was shown.
"""

import json
import queue
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import models, protocol, runs
from .session import Session
from .tools import ToolError

STATIC = Path(__file__).parent / "static"
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}
PAGES = {"/play": "play.html", "/watch": "watch.html", "/leaderboard": "leaderboard.html"}
HOME = "/play"
SNAPSHOT_WAIT_SECONDS = 30


class Hub:
    """Sends events to every open cube page."""

    def __init__(self):
        self.pages = set()
        self.lock = threading.Lock()

    def join(self):
        page = queue.Queue()
        with self.lock:
            self.pages.add(page)
        return page

    def leave(self, page):
        with self.lock:
            self.pages.discard(page)

    def count(self):
        with self.lock:
            return len(self.pages)

    def publish(self, event):
        with self.lock:
            for page in self.pages:
                page.put(event)


class BrowserRenderer:
    """Asks an open cube page for a picture of the cube."""

    def __init__(self, hub):
        self.hub = hub
        self.waiting = {}
        self.lock = threading.Lock()

    def snapshot(self, camera, move_count):
        if self.hub.count() == 0:
            raise ToolError("No cube page is open, so no picture can be taken. Open the page and try again.")
        request = uuid.uuid4().hex
        arrived = threading.Event()
        with self.lock:
            self.waiting[request] = {"arrived": arrived}
        self.hub.publish({"type": "snapshot", "id": request, "camera": camera, "move_count": move_count})
        answered = arrived.wait(SNAPSHOT_WAIT_SECONDS)
        with self.lock:
            answer = self.waiting.pop(request)
        if not answered:
            raise ToolError("The cube page did not send a picture in time. Keep its window visible and try again.")
        return answer["image"], answer["pattern"]

    def deliver(self, request, image, pattern):
        with self.lock:
            slot = self.waiting.get(request)
            if slot is None or "image" in slot:
                return
            slot["image"], slot["pattern"] = image, pattern
            slot["arrived"].set()


class App:
    """One cube and the pages watching it. player is None when a person plays."""

    def __init__(self, length, seed, player=None, name="You"):
        self.hub = Hub()
        # Set once a page has shown it can take a picture of the cube.
        self.ready = threading.Event()
        self.name = name
        self.renderer = BrowserRenderer(self.hub)
        self.player = player
        self.session = None
        self.new_session(length, seed)

    def new_session(self, length, seed=None):
        self.session = Session(self.renderer, self.hub.publish, length=length, seed=seed,
                               person=self.player is None, player=self.player or self.name)
        self.hub.publish({"type": "sync", "session": self.session.snapshot()})
        return self.session


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, status, body, content_type):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data, status=200):
            self._send(status, json.dumps(data).encode(), "application/json")

        def _body(self):
            length = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(length) or b"{}")

        def do_GET(self):
            path = self.path.split("?")[0]
            if path.startswith("/api/"):
                path = path.removesuffix(".json")
            if path == "/api/events":
                return self._events()
            if path == "/api/runs":
                listed = {name: model.describe() for name, model in models.load_models().items()}
                return self._json({"runs": runs.summaries(), "models": listed})
            if path == "/api/leaderboard":
                listed = {name: model.describe() for name, model in models.load_models().items()}
                return self._json({"rules_version": protocol.VERSION, "ladder": protocol.LADDER,
                                   "cubes": protocol.LADDER_RUNS, "models": runs.leaderboard(listed)})
            if path.startswith("/api/runs/"):
                run = runs.load(path.removeprefix("/api/runs/"))
                return self._json(run) if run else self._json({"error": "not found"}, 404)
            if path == "/":
                self.send_response(302)
                self.send_header("Location", HOME)
                self.end_headers()
                return
            # /watch, /watch/MODEL and /watch/MODEL/RUN are all the Watch page.
            page = "/watch" if path.startswith("/watch/") else path
            file = STATIC / PAGES.get(page, path.lstrip("/"))
            if file.parent != STATIC or not file.is_file():
                return self._json({"error": "not found"}, 404)
            self._send(200, file.read_bytes(), TYPES.get(file.suffix, "application/octet-stream"))

        def _events(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            page = app.hub.join()
            page.put({"type": "sync", "session": app.session.snapshot()})
            try:
                while True:
                    try:
                        event = page.get(timeout=15)
                        self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())
                    except queue.Empty:
                        self.wfile.write(b": still here\n\n")
                    self.wfile.flush()
            except OSError:
                pass
            finally:
                app.hub.leave(page)

        def do_POST(self):
            try:
                body = self._body()
            except ValueError:
                return self._json({"error": "bad request"}, 400)
            if self.path in ("/api/tool", "/api/new") and not app.session.person:
                return self._json({"error": "A model is playing this cube."}, 403)
            if self.path == "/api/tool":
                session = app.session
                entry = session.call(body.get("tool"), body.get("args"))
                # A person's attempt is saved the moment they submit.
                if session.submitted and entry["ok"] and entry["tool"] == "submit":
                    print(f"Saved to {runs.save(session)}")
                return self._json(entry)
            if self.path == "/api/new":
                try:
                    length = int(body.get("length", 20))
                except (TypeError, ValueError):
                    length = 20
                session = app.new_session(max(1, min(length, 40)), body.get("seed"))
                return self._json(session.snapshot())
            if self.path == "/api/ready":
                app.ready.set()
                return self._json({"ok": True})
            if self.path == "/api/snapshot":
                app.renderer.deliver(body.get("id"), body.get("image"), body.get("pattern"))
                return self._json({"ok": True})
            self._json({"error": "not found"}, 404)

    return Handler


def serve(port, length, seed, player=None, name="You"):
    """Start the server. Returns (server, app); call server.serve_forever() to run it."""
    app = App(length, seed, player, name)
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    server.daemon_threads = True
    return server, app
