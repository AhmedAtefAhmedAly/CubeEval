// The Watch section, three pages deep:
//   /watch/                     every model, most cubes solved first
//   /watch/?model=MODEL         that model's saved runs
//   /watch/?model=MODEL&run=RUN one run, played back on the cube
import { loadRecord, loadRuns, watchLink } from "./data.js";
import { BASE, createCube, entryElement, logoElement, showNumbers, sleep, START_VIEW } from "./shared.js";

const $ = (id) => document.getElementById(id);
const asked = new URLSearchParams(location.search);
const model = asked.get("model");
const run = asked.get("run");

if (model && run) showReplay(`models/${model}/${run}`, model);
else if (model) showModel(model);
else showModels();

// ---- Browsing ----

function make(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

// The models that have played, most cubes solved first, each with its cubes newest first.
async function loadModels() {
  const { models, cubes } = await loadRuns();
  const found = new Map();
  for (const cube of cubes) {
    if (!found.has(cube.model)) found.set(cube.model, { name: cube.model, about: models.get(cube.model), runs: [] });
    found.get(cube.model).runs.push(cube);
  }
  for (const entry of found.values()) entry.runs.sort((a, b) => b.started.localeCompare(a.started));
  const solved = (entry) => entry.runs.filter((cube) => cube.solved).length;
  const label = (entry) => entry.about?.label ?? entry.name;
  return [...found.values()].sort((a, b) => solved(b) - solved(a) || a.runs.length - b.runs.length
    || label(a).localeCompare(label(b)));
}

function summary(runs) {
  const solved = runs.filter((run) => run.solved).length;
  return `${runs.length} ${runs.length === 1 ? "run" : "runs"} · ${solved} solved`;
}

function tags(parent, about) {
  if (about?.size) parent.appendChild(make("span", "tag", `${about.size}B parameters`));
  if (about) parent.appendChild(make("span", "tag", about.open ? "Open weights" : "Closed"));
}

// /watch: one card per model, most cubes solved first.
async function showModels() {
  $("gallery").hidden = false;
  $("heading").textContent = "Watch";
  $("lead").textContent = "Choose a model to see its saved runs. Most cubes solved first.";
  const models = await loadModels();
  const cards = make("div", "cards");
  for (const entry of models) {
    const card = make("a", "card");
    card.href = watchLink(entry.name);
    const name = card.appendChild(make("div", "card-name"));
    if (entry.about?.logo) name.append(logoElement(entry.about.logo));
    name.append(entry.about?.label ?? entry.name);
    tags(name, entry.about);
    card.appendChild(make("div", "card-detail", summary(entry.runs)));
    cards.appendChild(card);
  }
  $("groups").replaceChildren(cards);
  $("none").hidden = models.length > 0;
  $("none").textContent = "No model has played yet.";
}

// One model's runs, newest first.
async function showModel(name) {
  const entry = (await loadModels()).find((candidate) => candidate.name === name);
  if (!entry) {
    location.replace(`${BASE}/watch`);
    return;
  }
  const label = entry.about?.label ?? entry.name;
  document.title = `${label} · Watch · CubeEval`;
  $("gallery").hidden = false;
  $("crumbs").hidden = false;
  $("heading").replaceChildren(...(entry.about?.logo ? [logoElement(entry.about.logo)] : []), label);
  tags($("heading"), entry.about);
  $("lead").textContent = summary(entry.runs);

  const table = make("table", "runs");
  const head = table.createTHead().insertRow();
  for (const title of ["Scramble", "Result", "Moves", "Looks", "Time", "Played", ""]) {
    head.appendChild(make("th", "", title)).scope = "col";
  }
  const body = table.createTBody();
  for (const run of entry.runs) {
    const row = body.insertRow();
    const result = (run.solved ? "Solved" : "Not solved") + (run.submitted ? "" : " (no submit)");
    row.appendChild(make("td", "", `${run.level}-turn`));
    row.appendChild(make("td", run.solved ? "solved" : "unsolved", result));
    row.appendChild(make("td", "number", run.moves));
    row.appendChild(make("td", "number", run.looks));
    row.appendChild(make("td", "number", `${run.seconds.toFixed(1)} s`));
    row.appendChild(make("td", "", new Date(run.started).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })));
    const link = make("a", "", "Watch");
    link.href = watchLink(name, run.id.split("/")[2]);
    link.setAttribute("aria-label", `Watch ${label}, ${run.level}-turn scramble, ${result}`);
    row.appendChild(make("td", "")).appendChild(link);
  }
  const group = make("section", "group");
  group.appendChild(table);
  $("groups").replaceChildren(group);
}

// ---- Playing a run back ----

async function showReplay(id, name) {
  const run = await loadRecord(id);
  if (!run) {
    location.replace(watchLink(name));
    return;
  }
  const log = run.log;
  $("replay").hidden = false;
  $("looks-stat").hidden = !run.tools.includes("look");
  $("up").href = watchLink(name);
  $("title").textContent = `${run.player.name} · ${run.cube.scramble.length}-turn scramble`;
  document.title = `${run.player.name}, ${run.cube.scramble.length}-turn scramble · Watch · CubeEval`;
  $("position").max = log.length;
  // Nothing can be pressed until the run is ready to play.
  const controls = [...document.querySelectorAll(".controls button, .controls input, .controls select")];
  for (const control of controls) control.disabled = true;

  let speed = 1;
  const cube = createCube($("player"), () => speed);
  const start = { moves: 0, looks: 0, elapsed: 0, finished: false, submitted: false, solved: null };

  // The cube and numbers as they stood after the first `count` steps.
  const at = (count) => {
    const done = log.slice(0, count);
    const calls = done.filter((entry) => entry.kind === "call");
    return {
      moves: calls.flatMap((entry) => (entry.ok && entry.tool === "turn" ? entry.applied : [])),
      camera: calls.length ? calls[calls.length - 1].camera : START_VIEW,
      stats: count ? done[count - 1].stats : start,
    };
  };

  // Pictures are not stored with a run, so each look is drawn again from the
  // cube and camera position recorded for it.
  const pictures = new Map();
  const looks = log.map((entry, index) => [entry, index]).filter(([entry]) => entry.image === true);
  for (const [n, [entry, index]] of looks.entries()) {
    $("status").textContent = `Drawing picture ${n + 1} of ${looks.length}`;
    cube.set(run.cube.scramble, at(index + 1).moves, entry.camera);
    pictures.set(index, (await cube.picture(entry.camera)).image);
  }

  let position = 0;
  let playing = false;
  let stepping = false;
  // Raised on every jump, so a step still being drawn knows it was overtaken.
  let era = 0;

  const add = (index) => {
    $("log").appendChild(entryElement(log[index], pictures.get(index)));
    $("log").scrollTop = $("log").scrollHeight;
  };

  const showControls = () => {
    $("position").value = position;
    $("counter").textContent = `${position} / ${log.length}`;
    $("toggle").textContent = playing ? "Pause" : position === log.length ? "Replay" : "Play";
  };

  // Jump straight to a point in the run, with no animation.
  const jump = (count) => {
    era += 1;
    stepping = false;
    position = count;
    const now = at(position);
    cube.set(run.cube.scramble, now.moves, now.camera);
    $("log").replaceChildren();
    for (let index = 0; index < position; index++) add(index);
    showNumbers(now.stats);
    showControls();
  };

  // Play the next step, animating the cube. Returns false at the end of the run.
  const step = async () => {
    if (stepping || position >= log.length) return false;
    stepping = true;
    const mine = era;
    const index = position;
    const entry = log[index];
    add(index);
    position += 1;
    showNumbers(entry.stats);
    showControls();
    if (entry.kind === "call" && entry.ok && entry.tool === "turn") await cube.turn(entry.applied);
    else if (entry.kind === "call" && entry.ok && entry.tool === "rotate_view") await cube.moveCamera(entry.camera);
    else await sleep((entry.kind === "call" ? 500 : Math.min(3000, 700 + entry.text.length * 20)) / speed);
    if (mine !== era) return false;
    stepping = false;
    return true;
  };

  const play = async () => {
    if (position === log.length) jump(0);
    playing = true;
    showControls();
    while (playing && await step());
    playing = false;
    showControls();
  };

  $("toggle").addEventListener("click", () => {
    if (playing) playing = false;
    else play();
    showControls();
  });
  $("next").addEventListener("click", () => { playing = false; step(); });
  $("back").addEventListener("click", () => { playing = false; jump(Math.max(0, position - 1)); });
  $("restart").addEventListener("click", () => { playing = false; jump(0); });
  $("position").addEventListener("input", () => { playing = false; jump(Number($("position").value)); });
  $("speed").addEventListener("change", () => { speed = Number($("speed").value); });

  for (const control of controls) control.disabled = false;
  jump(0);
}
