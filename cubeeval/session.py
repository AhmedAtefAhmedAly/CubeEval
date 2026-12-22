"""One attempt at one scrambled cube, played through four tools.

A model plays with all four tools. A person watches the live cube the whole
time, so a person's attempt leaves out look and uses the other three:

    look                  a picture of the cube from the current view
    rotate_view DIRECTION move the camera left, right, up or down
    turn MOVES            turn faces, e.g. R U R' F2
    submit                say the cube is finished; ends the attempt

Rules:
  - Face names follow the picture. F is the side face on the left of the
    picture and R the one on the right, wherever the camera is. B and L are
    the two hidden side faces behind them. U is always the top face and D the
    bottom face.
  - turn and rotate_view answer in words only. To see the cube, call look.
  - A half turn such as R2 counts as one move.
"""

import random
import threading
import time

from .cube import MOVES, Cube
from .twisty import pattern_to_state

# The camera sits at one of eight corners of the cube, so every view shows
# three faces. Longitude 45 shows the front and right faces; each step to the
# right adds 90 degrees.
LATITUDE = 35
LONGITUDES = (45, 135, 225, 315)
DIRECTIONS = ("left", "right", "up", "down")
MODEL_TOOLS = ("look", "rotate_view", "turn", "submit")
PERSON_TOOLS = ("rotate_view", "turn", "submit")

# The four side faces in the order the camera meets them when it moves right.
SIDE_FACES = "FRBL"


class ToolError(Exception):
    """A tool call that could not be carried out. The message is shown to the caller."""


def make_scramble(length, seed):
    """Random face turns, never the same face twice in a row.

    The length is how many turns were applied. The shortest solution can be
    shorter than that.
    """
    rng = random.Random(seed)
    moves = []
    while len(moves) < length:
        move = rng.choice(MOVES)
        if moves and moves[-1][0] == move[0]:
            continue
        moves.append(move)
    return moves


class Session:
    def __init__(self, renderer, publish, length=20, seed=None, tools=MODEL_TOOLS):
        self.renderer = renderer
        self.tools = tools
        self.publish = publish
        self.seed = seed if seed is not None else random.SystemRandom().randrange(10**9)
        self.scramble = make_scramble(length, self.seed)
        self.cube = Cube().apply_all(self.scramble)
        self.moves = []
        self.turn_side = 0
        self.from_above = True
        self.looks = 0
        self.log = []
        self.started = None
        self.finished = None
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
            "tools": self.tools,
            "scramble": self.scramble,
            "moves": self.moves,
            "camera": self.camera(),
            "log": self.log,
            "stats": self._stats(),
        }

    def _stats(self):
        return {
            "moves": len(self.moves),
            "looks": self.looks,
            "elapsed": round(self.elapsed(), 1),
            "running": self.started is not None and self.finished is None,
            "finished": self.finished is not None,
            "solved": self.solved,
        }

    def call(self, tool, args=None):
        """Run one tool call, record it, and return the record."""
        args = dict(args or {})
        if isinstance(args.get("moves"), str):
            args["moves"] = args["moves"].split()
        with self.lock:
            image = None
            moves_before = len(self.moves)
            try:
                if self.finished is not None:
                    raise ToolError("This attempt has ended. Start a new scramble to play again.")
                if tool not in self.tools:
                    raise ToolError(f"Unknown tool: {tool}. The tools are {', '.join(self.tools)}.")
                if self.started is None:
                    self.started = time.time()
                if tool == "look":
                    text, image = self._look()
                elif tool == "rotate_view":
                    text = self._rotate_view(args.get("direction"))
                elif tool == "turn":
                    text = self._turn(args.get("moves"))
                else:
                    text = self._submit()
                ok = True
            except ToolError as error:
                text, ok = str(error), False
            entry = {"n": len(self.log), "tool": tool, "args": args, "ok": ok, "text": text,
                     "image": image, "applied": self.moves[moves_before:], "camera": self.camera(), "stats": self._stats()}
            self.log.append(entry)
            self.publish({"type": "entry", "entry": entry})
            return entry

    def _look(self):
        image, pattern = self.renderer.snapshot(self.camera(), len(self.moves))
        if pattern_to_state(pattern) != self.cube.to_string():
            raise ToolError("The picture did not match the cube. No picture was returned.")
        self.looks += 1
        return "Picture of the cube from the current view.", image

    def _rotate_view(self, direction):
        if direction not in DIRECTIONS:
            raise ToolError("rotate_view needs a direction: left, right, up or down.")
        if direction == "right":
            self.turn_side = (self.turn_side + 1) % 4
        elif direction == "left":
            self.turn_side = (self.turn_side - 1) % 4
        elif self.from_above == (direction == "up"):
            where = "above" if self.from_above else "below"
            return f"The view is already from {where}. Nothing changed."
        else:
            self.from_above = direction == "up"
        return f"View moved {direction}."

    def _turn(self, moves):
        if not isinstance(moves, list) or not moves:
            raise ToolError("turn needs at least one move, for example: R U R' F2")
        bad = [m for m in moves if m not in MOVES]
        if bad:
            raise ToolError(f"Not a move: {' '.join(map(str, bad))}. Use U D L R F B, "
                            "optionally followed by ' or 2. Nothing was turned.")
        applied = [self._cube_move(m) for m in moves]
        self.cube.apply_all(applied)
        self.moves.extend(applied)
        return f"Turned {' '.join(moves)}. {len(self.moves)} moves made so far."

    def _cube_move(self, move):
        """Translate a move named from the current view into the cube's own face names."""
        face = move[0]
        if face in SIDE_FACES:
            face = SIDE_FACES[(SIDE_FACES.index(face) + self.turn_side) % 4]
        return face + move[1:]

    def _submit(self):
        self.finished = time.time()
        self.solved = self.cube.is_solved()
        result = "Solved" if self.solved else "Not solved"
        looks = f"{self.looks} looks, " if "look" in self.tools else ""
        return f"{result}. {len(self.moves)} moves, {looks}{self.elapsed():.1f} seconds."
