"""3x3 Rubik's cube simulator.

The cube sits in 3D space: x is right, y is up, z is toward the viewer.

The cube is stored as its 54 stickers. Each sticker records which small cube
it is on, which way it faces, and its colour letter.

A face turn is clockwise as seen when looking straight at that face, the
standard cube convention. It moves every sticker in that layer a quarter turn
around the face.

The state string lists the faces in the order U R F D L B, nine letters each,
read left to right and top to bottom as on an unfolded cube.
"""

FACES = {
    "U": (0, 1, 0),
    "R": (1, 0, 0),
    "F": (0, 0, 1),
    "D": (0, -1, 0),
    "L": (-1, 0, 0),
    "B": (0, 0, -1),
}
COLORS = {"U": "W", "R": "R", "F": "G", "D": "Y", "L": "O", "B": "B"}
ORDER = "URFDLB"

# For each face: the directions that read as "right" and "down" when the face
# is drawn in the standard unfolded net (U above F, D below F, B upright).
FRAMES = {
    "U": ((1, 0, 0), (0, 0, 1)),
    "R": ((0, 0, -1), (0, -1, 0)),
    "F": ((1, 0, 0), (0, -1, 0)),
    "D": ((1, 0, 0), (0, 0, -1)),
    "L": ((0, 0, 1), (0, -1, 0)),
    "B": ((-1, 0, 0), (0, -1, 0)),
}

MOVES = [f + s for f in ORDER for s in ("", "'", "2")]


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _rot_cw(v, axis):
    """Rotate v by -90 degrees about a unit axis: axis*(axis.v) - axis x v."""
    d = _dot(axis, v)
    c = _cross(axis, v)
    return (axis[0] * d - c[0], axis[1] * d - c[1], axis[2] * d - c[2])


def _facelet_keys():
    keys = []
    for face in ORDER:
        n = FACES[face]
        right, down = FRAMES[face]
        for r in range(3):
            for c in range(3):
                pos = tuple(n[i] + (c - 1) * right[i] + (r - 1) * down[i] for i in range(3))
                keys.append((pos, n))
    return keys


FACELET_KEYS = _facelet_keys()
SOLVED = "".join(COLORS[f] * 9 for f in ORDER)


def parse_move(move):
    """Return (face, quarter_turns_clockwise) or raise ValueError."""
    if move not in MOVES:
        raise ValueError(f"unknown move: {move!r}")
    turns = {"": 1, "2": 2, "'": 3}[move[1:]]
    return move[0], turns


def inverse(move):
    face, turns = parse_move(move)
    return face + {1: "'", 2: "2", 3: ""}[turns]


class Cube:
    def __init__(self, state=SOLVED):
        if len(state) != 54:
            raise ValueError("state must have 54 characters")
        self.stickers = dict(zip(FACELET_KEYS, state))

    def copy(self):
        return Cube(self.to_string())

    def to_string(self):
        return "".join(self.stickers[k] for k in FACELET_KEYS)

    def is_solved(self):
        return self.to_string() == SOLVED

    def apply(self, move):
        face, turns = parse_move(move)
        axis = FACES[face]
        for _ in range(turns):
            moved = {}
            for (pos, normal), color in self.stickers.items():
                if _dot(pos, axis) == 1:
                    moved[(_rot_cw(pos, axis), _rot_cw(normal, axis))] = color
                else:
                    moved[(pos, normal)] = color
            self.stickers = moved
        return self

    def apply_all(self, moves):
        for m in moves:
            self.apply(m)
        return self
