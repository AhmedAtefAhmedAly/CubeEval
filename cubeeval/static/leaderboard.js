// The Leaderboard page: every model's standing on the ladder under the current rules.
import { leaderboard } from "./board.js";
import { loadHumanLevels, loadRuns, site, watchLink } from "./data.js";

const $ = (id) => document.getElementById(id);

function make(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function cell(row, content, className = "") {
  const td = row.insertCell();
  td.className = className;
  td.append(content);
  return td;
}

const [{ models, cubes }, humans] = await Promise.all([loadRuns(), loadHumanLevels()]);
const board = { ladder: site.ladder.map((entry) => entry.level), tries: site.tries, models: leaderboard(models, cubes) };
const turns = (level) => `${level} turn${level === 1 ? "" : "s"}`;
const at = (model, level) => model.levels.find((entry) => entry.level === level);

function nameOf(model) {
  const name = make("span", "", model.label);
  if (model.size) name.append(make("span", "tag", `${model.size}B`));
  name.append(make("span", "tag", model.open ? "Open weights" : "Closed"));
  return name;
}

function dollars(amount) {
  if (amount === null) return "–";
  return amount < 0.01 ? "<$0.01" : `$${amount.toFixed(2)}`;
}

// One square for each cube a model may play at a level; a played cube links to its replay.
function strip(entry) {
  const squares = make("span", "strip");
  for (let index = 0; index < board.tries; index++) {
    const cube = entry.cubes[index];
    if (!cube) {
      squares.append(make("span", "square"));
      continue;
    }
    const outcome = cube.solved ? "solved" : cube.submitted ? "wrong" : "quit";
    const square = make("a", `square ${outcome}`);
    square.href = watchLink(...cube.id.split("/").slice(1));
    square.title = `Cube ${index + 1}: ${{ solved: "solved", wrong: "submitted, not solved", quit: "stopped without submitting" }[outcome]}`;
    squares.append(square);
  }
  return squares;
}

// A model solves a level with one cube, so what matters is which try it took.
function outcome(entry) {
  if (entry.solved) return make("span", "solved", `On try ${entry.cubes.findIndex((cube) => cube.solved) + 1}`);
  return make("span", "unsolved", `0 of ${entry.tried}`);
}

// People are shown as one row: the average of everyone who played a level.
const share = (human) => `${Math.round((100 * human.solved) / human.attempts)}% solved`;
const humanAt = (level) => humans.find((human) => human.level === level);

function humanRow(level) {
  const human = humanAt(level);
  if (!human) return;
  const row = $("rows").insertRow();
  row.className = "human";
  cell(row, "–", "number");
  cell(row, "Human average", "model");
  cell(row, "");
  cell(row, share(human), human.solved ? "solved" : "unsolved");
  cell(row, human.moves_when_solved === null ? "–" : human.moves_when_solved.toFixed(1), "number");
  cell(row, "–", "number");
  cell(row, "–", "number");
}

function show(level) {
  for (const tab of $("tabs").children) tab.setAttribute("aria-selected", tab.dataset.level === String(level));
  const reached = board.models.filter((model) => at(model, level));
  $("lead").textContent = `Can a model solve a Rubik's cube scrambled with ${turns(level)}, seeing it only in pictures? `
    + `Each model looks at the cube and turns it with the same tools you get on the Play page, with up to ${board.tries} cubes to solve one.`;
  // The count beside the leader follows the level being shown.
  $("solvers-label").textContent = `All models · ${turns(level)}`;
  $("solvers").textContent = `${reached.filter((model) => at(model, level).solved).length} of ${board.models.length}`;
  $("solvers-note").textContent = `models solved a ${level}-turn cube`;
  const tryOf = (model) => {
    const entry = at(model, level);
    return entry.solved ? entry.cubes.findIndex((cube) => cube.solved) : Infinity;
  };
  // Solvers first, by the try they solved on; then by fewer looks, then fewer moves.
  reached.sort((a, b) => tryOf(a) - tryOf(b)
    || at(a, level).looks - at(b, level).looks
    || (at(a, level).moves_when_solved ?? Infinity) - (at(b, level).moves_when_solved ?? Infinity)
    || a.label.localeCompare(b.label));
  $("rows").replaceChildren();
  humanRow(level);
  reached.forEach((model, index) => {
    const entry = at(model, level);
    const row = $("rows").insertRow();
    cell(row, String(index + 1).padStart(2, "0"), "number");
    cell(row, nameOf(model), "model");
    cell(row, strip(entry));
    cell(row, outcome(entry));
    cell(row, entry.moves_when_solved ?? "–", "number");
    cell(row, entry.looks ?? "–", "number");
    cell(row, dollars(entry.cost), "number");
  });
  const missing = board.models.length - reached.length;
  $("none").hidden = missing === 0;
  $("none").textContent = reached.length
    ? `${missing} more model${missing === 1 ? " has" : "s have"} not reached this level.`
    : "No model has reached this level yet.";
}

for (const level of board.ladder) {
  const tab = make("button", "tab", turns(level));
  tab.type = "button";
  tab.dataset.level = level;
  tab.setAttribute("role", "tab");
  tab.addEventListener("click", () => show(level));
  $("tabs").append(tab);
  $("across-head").append(Object.assign(make("th", "", turns(level)), { scope: "col" }));
}

if (humans.length) {
  const row = $("across").insertRow();
  row.className = "human";
  cell(row, "Human average", "model");
  for (const level of board.ladder) cell(row, humanAt(level) ? share(humanAt(level)) : "·", "number");
}

for (const model of board.models) {
  const row = $("across").insertRow();
  cell(row, nameOf(model), "model");
  for (const level of board.ladder) {
    const entry = at(model, level);
    cell(row, entry ? outcome(entry) : "·", "number");
  }
}

const leader = board.models.find((model) => model.highest);
$("leader-label").textContent = leader ? `Leader · ${turns(leader.highest)}` : "Leader";
$("leader").textContent = leader ? leader.label : "No cube solved yet";
$("ladder-rule").textContent = `Scrambles of ${board.ladder.join(", ")} turns. A model gets up to ${board.tries} cubes at a level. `
  + "The first one it solves moves it up; if it solves none, its ladder ends there.";

// Open on the hardest level any model has solved, or the first one.
show(Math.max(board.ladder[0], ...board.models.map((model) => model.highest)));
