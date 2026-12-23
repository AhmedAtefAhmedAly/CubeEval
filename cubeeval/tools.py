"""The tools a player uses on the cube.

Every tool is described once, here: its name, what it does, what it accepts,
an example, and the code that carries it out. The web page and a model both
take their tools from this file, so a person and a model are offered the same
tools in the same words.

    for_web(tools)    what the page needs to show the tools and read what is typed
    for_model(tools)  the same tools as function definitions for a model
"""

import time
from dataclasses import dataclass
from typing import Callable

from .cube import MOVES
from .twisty import pattern_to_state

# The four side faces in the order the camera meets them when it moves right.
SIDE_FACES = "FRBL"


class ToolError(Exception):
    """A tool call that could not be carried out. The message is shown to the caller."""


class PictureUnavailable(ToolError):
    """No picture of the cube could be taken. That is the benchmark failing, not
    the player, so an attempt it happens in is not a result."""


@dataclass(frozen=True)
class Parameter:
    name: str
    description: str
    choices: tuple       # every value that is accepted
    hint: str            # how to say the choices in a sentence
    many: bool = False   # True when the parameter takes a list of values


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    example: str
    run: Callable                # run(session, **arguments) -> text, or (text, picture)
    parameters: tuple = ()
    for_people: bool = True      # False for a tool only a model needs

    def call(self, session, arguments):
        """Check the arguments, then run the tool."""
        known = {p.name for p in self.parameters}
        extra = sorted(set(arguments) - known)
        if extra:
            raise ToolError(f"{self.name} does not take {', '.join(extra)}. Example: {self.example}")
        checked = {}
        for parameter in self.parameters:
            value = arguments.get(parameter.name)
            if parameter.many and isinstance(value, str):
                value = value.split()
            values = value if parameter.many else [value]
            if not isinstance(values, list) or not values or values == [None]:
                raise ToolError(f"{self.name} needs {parameter.name}. {parameter.hint} Example: {self.example}")
            # Capitals do not matter: r u' is read as R U', and LEFT as left.
            spelling = {choice.lower(): choice for choice in parameter.choices}
            cleaned = [spelling.get(str(v).strip().lower()) for v in values]
            bad = [str(v) for v, clean in zip(values, cleaned) if clean is None]
            if bad:
                raise ToolError(f"Not accepted for {parameter.name}: {' '.join(bad)}. {parameter.hint} "
                                f"Nothing was done. Example: {self.example}")
            checked[parameter.name] = cleaned if parameter.many else cleaned[0]
        return self.run(session, **checked)


def look(session):
    picture, pattern = session.renderer.snapshot(session.camera(), len(session.moves))
    if pattern_to_state(pattern) != session.cube.to_string():
        raise PictureUnavailable("The picture did not match the cube. No picture was returned.")
    session.looks += 1
    return "Picture of the cube from the current view.", picture


def rotate_view(session, direction):
    if direction == "right":
        session.turn_side = (session.turn_side + 1) % 4
    elif direction == "left":
        session.turn_side = (session.turn_side - 1) % 4
    elif session.from_above == (direction == "up"):
        where = "above" if session.from_above else "below"
        return f"The view is already from {where}. Nothing changed."
    else:
        session.from_above = direction == "up"
    return f"View moved {direction}."


def turn(session, moves):
    applied = [cube_move(move, session.turn_side) for move in moves]
    session.cube.apply_all(applied)
    session.moves.extend(applied)
    return f"Turned {' '.join(moves)}. {len(session.moves)} moves made so far."


def cube_move(move, turn_side):
    """Translate a move named from the current view into the cube's own face names."""
    face = move[0]
    if face in SIDE_FACES:
        face = SIDE_FACES[(SIDE_FACES.index(face) + turn_side) % 4]
    return face + move[1:]


def submit(session):
    session.finished = time.time()
    session.submitted = True
    session.solved = session.cube.is_solved()
    result = "Solved" if session.solved else "Not solved"
    looks = f"{session.looks} looks, " if LOOK in session.tools else ""
    return f"{result}. {len(session.moves)} moves, {looks}{session.elapsed():.1f} seconds."


LOOK = Tool(
    name="look",
    description="Get a picture of the cube from the current view.",
    example="look",
    run=look,
    for_people=False,
)

ROTATE_VIEW = Tool(
    name="rotate_view",
    description="Move the camera left, right, up or down. The cube does not change.",
    example="rotate_view left",
    run=rotate_view,
    parameters=(
        Parameter(
            name="direction",
            description="Which way to move the camera.",
            choices=("left", "right", "up", "down"),
            hint="Use left, right, up or down.",
        ),
    ),
)

TURN = Tool(
    name="turn",
    description="Turn faces, in order. F and R are the two side faces in the picture, U the "
                "top, D the bottom, B and L the hidden sides. Add ' for counter-clockwise or 2 "
                "for a half turn.",
    example="turn R U' F2",
    run=turn,
    parameters=(
        Parameter(
            name="moves",
            description="The moves to make, in order.",
            choices=tuple(MOVES),
            hint="Use U D L R F B, optionally followed by ' or 2.",
            many=True,
        ),
    ),
)

SUBMIT = Tool(
    name="submit",
    description="Finish. Reports whether the cube is solved.",
    example="submit",
    run=submit,
)

TOOLS = (LOOK, ROTATE_VIEW, TURN, SUBMIT)


def tools_for(person):
    """The tools for a person's attempt, or for a model's."""
    return tuple(tool for tool in TOOLS if tool.for_people or not person)


def for_web(tools):
    """The tools as the page needs them: what to show and how to read what is typed."""
    return [{
        "name": tool.name,
        "description": tool.description,
        "example": tool.example,
        "parameters": [{"name": p.name, "many": p.many, "choices": list(p.choices), "hint": p.hint}
                       for p in tool.parameters],
    } for tool in tools]


def for_model(tools):
    """The tools as function definitions, in the format model APIs accept."""
    definitions = []
    for tool in tools:
        properties = {}
        for p in tool.parameters:
            one = {"type": "string", "enum": list(p.choices)}
            properties[p.name] = ({"type": "array", "items": one, "minItems": 1} if p.many else one)
            properties[p.name]["description"] = p.description
        definitions.append({
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": [p.name for p in tool.parameters],
                    "additionalProperties": False,
                },
            },
        })
    return definitions
