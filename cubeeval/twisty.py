"""Reads the state of the on-screen cube (the cubing.js twisty player).

The player describes a cube as pieces in slots. This turns that description
into our 54-letter state string, so a picture taken from the player can be
checked against the simulator before anyone is shown it.

The slot order and the meaning of "orientation" were worked out from the
player itself; tests/test_twisty.py holds the recorded examples.
"""

from .cube import COLORS, FACELET_KEYS, FACES

EDGE_SLOTS = "UF UR UB UL DF DR DB DL FR FL BR BL".split()
CORNER_SLOTS = "UFR URB UBL ULF DRF DFL DLB DBR".split()
CENTER_SLOTS = "ULFRBD"

_INDEX = {key: i for i, key in enumerate(FACELET_KEYS)}


def _sticker_indexes(slot):
    """Where each sticker of a slot sits in the state string, in slot-name order."""
    pos = tuple(sum(FACES[f][i] for f in slot) for i in range(3))
    return [_INDEX[(pos, FACES[f])] for f in slot]


def pattern_to_state(pattern):
    """Convert the player's pattern data to our state string."""
    state = [None] * 54
    centers = pattern["CENTERS"]["pieces"]
    for slot, face in enumerate(CENTER_SLOTS):
        state[_INDEX[(FACES[face], FACES[face])]] = COLORS[CENTER_SLOTS[centers[slot]]]
    for slots, orbit in ((EDGE_SLOTS, pattern["EDGES"]), (CORNER_SLOTS, pattern["CORNERS"])):
        for slot, name in enumerate(slots):
            piece = slots[orbit["pieces"][slot]]
            twist = orbit["orientation"][slot]
            for j, index in enumerate(_sticker_indexes(name)):
                state[index] = COLORS[piece[(j + twist) % len(name)]]
    return "".join(state)
