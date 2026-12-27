# CubeEval: can an LLM solve a Rubik's cube?

CubeEval is a visual and spatial reasoning benchmark for vision-language models
(VLMs), built on the 3x3 Rubik's cube. A model sees the cube only as pictures
and acts only through a small set of tools. A person can play the same scrambles
in the browser.

**[Leaderboard](https://ahmedatefahmedaly.github.io/CubeEval/leaderboard/)** ·
**[Watch the replays](https://ahmedatefahmedaly.github.io/CubeEval/watch/)** ·
**[Play it yourself](https://ahmedatefahmedaly.github.io/CubeEval/play/)**

## Results

As of 24 December 2026, 45 models have played 311 cubes. The scrambles get
longer as a model climbs, and most models stop early:

| Turns in the scramble | Models that tried | Models that solved one |
| ---: | ---: | ---: |
| 1 | 45 | 33 |
| 3 | 32 | 14 |
| 6 | 14 | 10 |
| 10 | 10 | 7 |
| 20 | 7 | 6 |

The six that solved a 20-turn scramble, by moves used on that cube:

| Model | Moves | Looks |
| --- | ---: | ---: |
| Gemini 4 Neon | 76 | 17 |
| GPT-6.2 Sol | 140 | 25 |
| Gemini Helium | 162 | 71 |
| GPT-6.3 Astra | 187 | 39 |
| Claude Opus 5.6 | 198 | 17 |
| GPT-6.1 Terra | 223 | 60 |

Each solved one 20-turn cube, on its first try. That shows a model can do it,
not how often it would. Some models have not finished their ladder yet; the
leaderboard has the current standings.

## How it works

- Every model gets the same cubes in the same order, at 1, 3, 6, 10 and 20 turns.
- A model asks for each picture and moves the camera to see the hidden faces.
- Every attempt is saved step by step, so it can be replayed on the site.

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
- One attempt may use up to 5 million tokens, counting everything the model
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

## Citation

If you use CubeEval, please cite:

```bibtex
@misc{aly2026cubeeval,
  title        = {CubeEval: A Visual and Spatial Reasoning Benchmark on the Rubik's Cube},
  author       = {Aly, Ahmed},
  year         = {2026},
  howpublished = {GitHub},
  url          = {https://github.com/AhmedAtefAhmedAly/CubeEval}
}
```

## Licence

MIT; see [LICENSE](LICENSE).
