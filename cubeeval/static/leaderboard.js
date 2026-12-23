// The Leaderboard page: every model's standing on the ladder under the current rules.
import { BASE } from "./shared.js";

const $ = (id) => document.getElementById(id);

const board = await fetch(`${BASE}/api/leaderboard.json`).then((response) => response.json());
$("lead").textContent = `How far each model climbed the ladder, under rules version ${board.rules_version}.`;
$("how").textContent = `Every model gets ${board.cubes} cubes. It starts on a ${board.ladder[0]}-turn scramble; `
  + `each cube it solves moves it up a level (${board.ladder.join(", ")} turns) and a failed cube keeps it where it is. `
  + "Models are ranked by the highest level solved, then by cubes solved, then by fewer moves. "
  + "Looks and time are averages over all of a model's cubes.";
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
  const unfinished = model.cubes < model.of ? ` (ladder stopped at ${model.cubes})` : "";
  cell(row, `${model.solved} of ${model.cubes}${unfinished}`);
  cell(row, model.levels.map((level) => `${level.level}-turn: ${level.solved}/${level.tried}`).join(" · "), "number");
  cell(row, model.moves_when_solved ?? "–", "number");
  cell(row, model.looks ?? "–", "number");
  cell(row, model.seconds === null ? "–" : `${model.seconds} s`, "number");
});
