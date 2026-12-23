// The Leaderboard page: every model's standing on the ladder under the current rules.
import { BASE } from "./shared.js";

const $ = (id) => document.getElementById(id);

const board = await fetch(`${BASE}/api/leaderboard.json`).then((response) => response.json());
$("lead").textContent = `How far each model climbed the ladder, under rules version ${board.rules_version}.`;
$("none").hidden = board.models.length > 0;

function cell(row, text, className = "") {
  const td = row.insertCell();
  td.className = className;
  td.textContent = text;
  return td;
}

board.models.forEach((model, index) => {
  const row = $("rows").insertRow();
  cell(row, index + 1, "number");
  const name = cell(row, model.label, "model");
  for (const tag of [model.size ? `${model.size}B` : null, model.local === true ? "Local" : model.local === false ? "Hosted" : null]) {
    if (!tag) continue;
    const span = document.createElement("span");
    span.className = "tag";
    span.textContent = tag;
    name.appendChild(span);
  }
  cell(row, model.highest ? `${model.highest}-turn` : "None", model.highest ? "solved" : "unsolved");
  // A ladder still being climbed shows how many of its cubes have been played.
  const unfinished = model.cubes < model.of ? ` (${model.cubes} of ${model.of} played)` : "";
  cell(row, `${model.solved} of ${model.cubes}${unfinished}`);
  cell(row, model.levels.map((level) => `${level.level}-turn: ${level.solved}/${level.tried}`).join(" · "), "number");
  cell(row, model.moves_when_solved ?? "–", "number");
  cell(row, model.looks ?? "–", "number");
  cell(row, model.seconds === null ? "–" : `${model.seconds} s`, "number");
  // How the same model did on another benchmark that gives the cube as text.
  const scores = board.as_text.solved[model.label];
  cell(row, scores ? scores.map((solved, at) => `${board.as_text.lengths[at]}-move: ${solved}/10`).join(" · ") : "–", "number");
});

const source = document.createElement("a");
source.href = board.as_text.url;
source.textContent = board.as_text.name;
$("source").append("From text: cubes solved when the whole cube is given as text and the answer written in one reply, from ",
  source, `, updated ${board.as_text.updated}.`);
