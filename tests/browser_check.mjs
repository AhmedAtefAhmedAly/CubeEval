// Plays written-out games through the browser's cube code and prints what
// happened, so tests/test_browser.py can compare it with Python.
// Reads {"tools": [...], "games": [{"scramble": [...], "calls": [[name, args], ...]}]} from standard input.
import { readFileSync } from "node:fs";
import { SOLVED, applyMoves, randomScramble } from "../cubeeval/static/cube.js";
import { createGame } from "../cubeeval/static/game.js";

const { tools, games } = JSON.parse(readFileSync(0, "utf8"));
const played = games.map(({ scramble, calls }) => {
  const game = createGame(tools, scramble, () => 0);
  return {
    start: applyMoves(SOLVED, scramble),
    entries: calls.map(([name, args]) => {
      const { tool, ok, text, applied, camera, state, stats } = game.call(name, args);
      return { tool, ok, text, applied, camera, state, moves: stats.moves, finished: stats.finished, solved: stats.solved };
    }),
  };
});
const scrambles = Array.from({ length: 200 }, () => randomScramble(20));
console.log(JSON.stringify({ played, scrambles }));
