# CubeEval

Can you beat an LLM at a Rubik's cube?

CubeEval is an interactive benchmark for visual and spatial reasoning, built on
the 3x3 Rubik's cube. A model sees the cube only as pictures and acts only
through a small set of tools. A person can play the same scramble with the same
tools.

Play, watch the models and see the leaderboard at
**https://ahmedatefahmedaly.github.io/CubeEval/**

## Status

Early. What works today:

- a 3x3 cube simulator, tested against a physical cube's turns
- playing in the browser: you solve a scrambled cube by typing tool calls
- running a model on a cube, with every step saved and replayable
- a ladder that every model climbs, and a leaderboard built from it

Not built yet: saving people's attempts, and people competing with models.

## Play

Open the site and choose Play. To run it on your own computer instead, you need
Python 3.11 or later and a browser with an internet connection:

```bash
python3 -m cubeeval
```

Type a tool call in the box on the right and press Enter:

| Tool | Example | What it does |
| --- | --- | --- |
| `rotate_view` | `rotate_view left` | Moves the camera left, right, up or down |
| `turn` | `turn R U' F2` | Turns one or more faces |
| `submit` | `submit` | Ends the attempt and says whether the cube is solved |

A model also gets `look`, which returns a 512×512 picture of the three faces in
view. A person watches the cube the whole time, so a person's attempt leaves
`look` out.

## Run a model

Models are listed in `models.toml`. Each needs an OpenAI-compatible server,
local or hosted.

```bash
python3 -m cubeeval run qwen --length 3
python3 -m cubeeval bench qwen
```

`run` plays one cube while you watch. `bench` puts the model through the
ladder: levels of 1, 3, 6, 10 and 20 turns, with up to ten cubes at each. The
first cube it solves at a level moves it up to the next; if it solves none of
the ten, its ladder ends there. Every attempt is saved under `runs/`.

## Rules

- Face letters follow the picture. `F` is the side face on the left of the
  picture and `R` the one on the right, wherever the camera is. `U` is always
  the top and `D` the bottom.
- `'` means counter-clockwise and `2` means a half turn. A half turn counts as
  one move.
- `turn` and `rotate_view` answer in words only.
- A model is told only: "Solve the Rubik's cube using the tools. Call submit when
  it is solved." It gets no reward, no hints and no training.
- `submit` ends the attempt, solved or not. There is no limit on turns.
- One attempt may use up to 10 million tokens, counting everything the model
  reads and writes. Past that it ends, not solved.
- The clock starts on the first tool call.

## Tests

```bash
python3 -m unittest discover -s tests
```

## Credits

The on-screen cube is the twisty player from
[cubing.js](https://github.com/cubing/cubing.js) (MPL-2.0 or GPL-3.0-or-later),
loaded from cdn.cubing.net.
