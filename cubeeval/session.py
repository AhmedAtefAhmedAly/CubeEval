"""One attempt at one scrambled cube.

A session holds the cube, the camera and the record of every tool call. The
tools themselves are in tools.py.
"""

import json
import random
import threading
import time

from .cube import MOVES, Cube
from .tools import PictureUnavailable, ToolError, for_web, tools_for

# The camera sits at one of eight corners of the cube, so every view shows
# three faces. Longitude 45 shows the front and right faces; each step to the
# right adds 90 degrees.
LATITUDE = 35
LONGITUDES = (45, 135, 225, 315)
OPPOSITE = {"U": "D", "D": "U", "L": "R", "R": "L", "F": "B", "B": "F"}


def make_scramble(length, seed):
    """Random face turns with no turn that plainly undoes or merges with an earlier one.

    A face is never turned twice in a row, and never again straight after its
    opposite face (R L R is the same as R2 L). The length is how many turns
    were applied; the shortest solution can still be shorter than that.
    """
    rng = random.Random(seed)
    moves = []
    while len(moves) < length:
        face = rng.choice(MOVES)[0]
        if moves and moves[-1][0] == face:
            continue
        if len(moves) > 1 and moves[-2][0] == face and OPPOSITE[face] == moves[-1][0]:
            continue
        moves.append(face + rng.choice(("", "'", "2")))
    return moves


class Session:
    def __init__(self, renderer, publish, length=20, seed=None, person=False, player="You", scramble=None):
        self.renderer = renderer
        self.publish = publish
        self.person = person
        self.player = player
        self.tools = tools_for(person)
        self.seed = seed if seed is not None else random.SystemRandom().randrange(10**9)
        self.scramble = list(scramble) if scramble else make_scramble(length, self.seed)
        self.cube = Cube().apply_all(self.scramble)
        self.moves = []
        self.turn_side = 0
        self.from_above = True
        self.looks = 0
        # Tokens a model took in and gave out over the attempt, for working out cost.
        self.tokens = {"in": 0, "out": 0}
        self.log = []
        self.started = None
        self.finished = None
        # Set when the attempt could not really take place, such as a model
        # that never answered. Such an attempt is not a result.
        self.fault = None
        self.submitted = False
        self.solved = None
        self.lock = threading.Lock()

    def camera(self):
        return {"latitude": LATITUDE if self.from_above else -LATITUDE,
                "longitude": LONGITUDES[self.turn_side]}

    def elapsed(self):
        if self.started is None:
            return 0.0
        return (self.finished or time.time()) - self.started

    def snapshot(self):
        """Everything a viewer page needs to draw this attempt from scratch."""
        return {
            "seed": self.seed,
            "person": self.person,
            "player": self.player,
            "tools": for_web(self.tools),
            "scramble": self.scramble,
            "moves": self.moves,
            "camera": self.camera(),
            "log": self.log,
            "stats": self.stats(),
        }

    def stats(self):
        return {
            "moves": len(self.moves),
            "looks": self.looks,
            "elapsed": round(self.elapsed(), 1),
            "running": self.started is not None and self.finished is None,
            "finished": self.finished is not None,
            "submitted": self.submitted,
            "solved": self.solved,
        }

    def call(self, name, arguments=None):
        """Run one tool call, record it, and return the record."""
        with self.lock:
            picture = None
            moves_before = len(self.moves)
            try:
                # A model sends its arguments as text; a page sends them ready to use.
                if isinstance(arguments, str):
                    try:
                        arguments = json.loads(arguments or "{}")
                    except ValueError:
                        arguments = {"arguments": arguments}
                        raise ToolError("The arguments could not be read. Send them as a JSON object.")
                if arguments is None:
                    arguments = {}
                if not isinstance(arguments, dict):
                    arguments = {"arguments": arguments}
                    raise ToolError("The arguments must be a JSON object.")
                if self.finished is not None:
                    raise ToolError("This attempt has ended. Start a new scramble to play again.")
                wanted = str(name).strip().lower()
                tool = next((t for t in self.tools if t.name == wanted), None)
                if tool is None:
                    names = ", ".join(t.name for t in self.tools)
                    raise ToolError(f"Unknown tool: {name}. The tools are {names}.")
                if self.started is None:
                    self.started = time.time()
                name = tool.name
                result = tool.call(self, arguments)
                text, picture = result if isinstance(result, tuple) else (result, None)
                ok = True
            except ToolError as error:
                text, ok = str(error), False
                if isinstance(error, PictureUnavailable):
                    # Without a picture the player is blind through no fault
                    # of its own, so the attempt ends here and is not a result.
                    self.fault = text
                    self.finished = time.time()
                    self.solved = self.cube.is_solved()
            return self._record(kind="call", tool=name, args=arguments, ok=ok, text=text, image=picture,
                                applied=self.moves[moves_before:], camera=self.camera())

    def say(self, text, thinking=False):
        """Record something the player said. thinking marks reasoning shown before an answer."""
        with self.lock:
            return self._record(kind="thinking" if thinking else "say", text=text)

    def stop(self, reason, fault=False):
        """End the attempt without a submit, and record why."""
        with self.lock:
            if fault:
                self.fault = reason
            if self.finished is None:
                self.finished = time.time()
                self.solved = self.cube.is_solved()
            return self._record(kind="stop", text=reason)

    def _record(self, **fields):
        entry = {"n": len(self.log), **fields, "state": self.cube.to_string(), "stats": self.stats()}
        self.log.append(entry)
        self.publish({"type": "entry", "entry": entry})
        return entry
