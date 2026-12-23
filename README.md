# CubeEval

Can you beat an LLM at a Rubik's cube?

CubeEval is an interactive benchmark for visual and spatial reasoning, built on
the 3x3 Rubik's cube. A model sees the cube only as pictures and acts only
through a small set of tools. A person can play the same scramble with the same
tools, so the two can be compared.

## Status

Early. What works today:

- a 3x3 cube simulator, tested against a physical cube's turns
- a browser page where a person solves a scrambled cube by typing tool calls
- the tools a model will use, including a picture of the cube that is checked
  against the simulator before it is returned

Not built yet: connecting a model to the tools, a page for watching a model
solve, saved runs, and scoring.

## Play

Needs Python 3.11 or later (tested on 3.12) and a browser with an internet connection. Nothing
to install.

```bash
python3 -m cubeeval
```

This opens the cube at `http://127.0.0.1:8765/play`. Type a tool call in the box
on the right and press Enter:

| Tool | Example | What it does |
| --- | --- | --- |
| `rotate_view` | `rotate_view left` | Moves the camera left, right, up or down |
| `turn` | `turn R U' F2` | Turns one or more faces |
| `submit` | `submit` | Ends the attempt and says whether the cube is solved |

A model also gets `look`, which returns a 512×512 picture of the three faces in
view. A person watches the live cube, so a person's attempt leaves `look` out.

Options: `--length 20` sets the number of scramble turns, `--seed 7` repeats a
particular scramble, `--port` changes the port.

## Rules

- Face letters follow the picture. `F` is the side face on the left of the
  picture and `R` the one on the right, wherever the camera is. `U` is always
  the top and `D` the bottom.
- `'` means counter-clockwise and `2` means a half turn. A half turn counts as
  one move.
- `turn` and `rotate_view` answer in words only.
- The clock starts on the first tool call.

## Tests

```bash
python3 -m unittest discover -s tests
```

## Credits

The on-screen cube is the twisty player from
[cubing.js](https://github.com/cubing/cubing.js) (MPL-2.0 or GPL-3.0-or-later),
loaded from cdn.cubing.net.
