// One attempt at one scrambled cube, played in the browser. This mirrors
// cubeeval/session.py and the tools in cubeeval/tools.py; tests/test_browser.py
// plays the same calls through both and checks every reply matches.
//
// The tools themselves (names, descriptions, what they accept) are not written
// here. They come from tools.py, so a person and a model are offered the same
// tools in the same words.
import { SOLVED, applyMoves, cubeMove } from "./cube.js";

const LATITUDE = 35;
const LONGITUDES = [45, 135, 225, 315];

export function createGame(tools, scramble, now = () => Date.now() / 1000) {
  const game = {
    scramble,
    state: applyMoves(SOLVED, scramble),
    moves: [],
    log: [],
    turnSide: 0,
    fromAbove: true,
    started: null,
    finished: null,
    submitted: false,
    solved: null,
  };

  const camera = () => ({ latitude: game.fromAbove ? LATITUDE : -LATITUDE, longitude: LONGITUDES[game.turnSide] });
  const elapsed = () => (game.started === null ? 0 : (game.finished ?? now()) - game.started);
  const stats = () => ({
    moves: game.moves.length,
    looks: 0,
    elapsed: Math.round(elapsed() * 10) / 10,
    running: game.started !== null && game.finished === null,
    finished: game.finished !== null,
    submitted: game.submitted,
    solved: game.solved,
  });

  const run = {
    rotate_view({ direction }) {
      if (direction === "right") game.turnSide = (game.turnSide + 1) % 4;
      else if (direction === "left") game.turnSide = (game.turnSide + 3) % 4;
      else if (game.fromAbove === (direction === "up")) {
        return `The view is already from ${game.fromAbove ? "above" : "below"}. Nothing changed.`;
      } else game.fromAbove = direction === "up";
      return `View moved ${direction}.`;
    },
    turn({ moves }) {
      const applied = moves.map((move) => cubeMove(move, game.turnSide));
      game.state = applyMoves(game.state, applied);
      game.moves.push(...applied);
      return `Turned ${moves.join(" ")}. ${game.moves.length} moves made so far.`;
    },
    submit() {
      game.finished = now();
      game.submitted = true;
      game.solved = game.state === SOLVED;
      return `${game.solved ? "Solved" : "Not solved"}. ${game.moves.length} moves, ${elapsed().toFixed(1)} seconds.`;
    },
  };

  // Check the arguments against what the tool accepts. Capitals do not matter.
  function check(tool, given) {
    const known = tool.parameters.map((parameter) => parameter.name);
    const extra = Object.keys(given).filter((name) => !known.includes(name)).sort();
    if (extra.length) throw new Error(`${tool.name} does not take ${extra.join(", ")}. Example: ${tool.example}`);
    const checked = {};
    for (const parameter of tool.parameters) {
      let value = given[parameter.name];
      if (parameter.many && typeof value === "string") value = value.split(/\s+/).filter(Boolean);
      const values = parameter.many ? value : [value];
      if (!Array.isArray(values) || values.length === 0 || values[0] === undefined || values[0] === null) {
        throw new Error(`${tool.name} needs ${parameter.name}. ${parameter.hint} Example: ${tool.example}`);
      }
      const cleaned = values.map((one) => parameter.choices.find((choice) => choice.toLowerCase() === String(one).trim().toLowerCase()));
      const bad = values.filter((one, index) => cleaned[index] === undefined);
      if (bad.length) {
        throw new Error(`Not accepted for ${parameter.name}: ${bad.join(" ")}. ${parameter.hint} `
          + `Nothing was done. Example: ${tool.example}`);
      }
      checked[parameter.name] = parameter.many ? cleaned : cleaned[0];
    }
    return checked;
  }

  // Run one tool call, record it, and return the record.
  game.call = (name, given = {}) => {
    const movesBefore = game.moves.length;
    let ok = true;
    let text;
    try {
      if (game.finished !== null) throw new Error("This attempt has ended. Start a new scramble to play again.");
      const tool = tools.find((candidate) => candidate.name === String(name).trim().toLowerCase());
      if (!tool) throw new Error(`Unknown tool: ${name}. The tools are ${tools.map((one) => one.name).join(", ")}.`);
      if (game.started === null) game.started = now();
      name = tool.name;
      text = run[tool.name](check(tool, given));
    } catch (error) {
      ok = false;
      text = error.message;
    }
    const entry = {
      n: game.log.length, kind: "call", tool: name, args: given, ok, text, image: null,
      applied: game.moves.slice(movesBefore), camera: camera(), state: game.state, stats: stats(),
    };
    game.log.push(entry);
    return entry;
  };
  game.camera = camera;
  game.stats = stats;
  return game;
}
