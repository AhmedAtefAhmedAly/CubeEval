"""The rules of a run. They are the same for every model.

Change anything here and results are no longer comparable with earlier ones,
so raise VERSION when you do. The version is recorded with every attempt.
"""

VERSION = 2

# Everything a model is told before it starts. How an attempt is scored is
# deliberately left out.
INSTRUCTIONS = "Solve the Rubik's cube using the tools. Call submit when it is solved."

# There is no limit on turns. An attempt ends when the model submits, stops
# answering with a tool call, or can no longer be reached.

# Asks the model for its most likely answer each time, to keep runs as
# repeatable as a model allows.
TEMPERATURE = 0

# The ladder every model climbs for the leaderboard. A model gets LADDER_RUNS
# cubes in total. It starts on the first level; each cube it solves moves it
# up one level, and a cube it fails keeps it where it is. A level is the
# number of turns in the scramble.
LADDER = (1, 3, 7, 20)
LADDER_RUNS = 10


def ladder_seed(level, attempt):
    """The scramble seed for a model's nth cube at a level. It is the same for every model.

    No two cubes at a level have the same scramble. That matters most at the
    lowest level, where only 18 one-turn scrambles exist.
    """
    from .session import make_scramble
    seen = []
    seed = level * 1000
    while True:
        scramble = make_scramble(level, seed)
        if scramble not in seen:
            if len(seen) == attempt:
                return seed
            seen.append(scramble)
        seed += 1
