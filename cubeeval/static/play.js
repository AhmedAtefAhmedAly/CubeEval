// The Play page: you solve a scrambled cube by typing tool calls. Everything
// happens in the browser, so the page works anywhere it is opened.
import { BASE, createCube, entryElement, showNumbers } from "./shared.js";
import { createGame } from "./game.js";

const $ = (id) => document.getElementById(id);
const cube = createCube($("player"));
const { tools, ladder } = await fetch(`${BASE}/api/site.json`).then((response) => response.json());
let game;

// You choose a level; its cubes are the ones every model gets, in the same order.
const next = new Map(ladder.map(({ level }) => [level, 0]));
for (const { level } of ladder) $("level").add(new Option(`${level} turn${level === 1 ? "" : "s"}`, level));

// Calls are drawn strictly one after another, so a camera move never starts
// while a turn is still being shown.
let chain = Promise.resolve();
const enqueue = (work) => { chain = chain.then(work).catch((error) => console.error(error)); };

function newGame(level) {
  const { cubes } = ladder.find((entry) => entry.level === level);
  game = createGame(tools, cubes[next.get(level) % cubes.length]);
  next.set(level, next.get(level) + 1);
  cube.set(game.scramble, [], game.camera());
  $("log").replaceChildren();
  $("congrats").hidden = true;
  const hint = document.createElement("li");
  hint.className = "empty";
  hint.textContent = "Type a tool call below to begin. The clock starts on your first call.";
  $("log").appendChild(hint);
  showNumbers(game.stats());
}

// The tool row is built from the same tool list a model is given. A tool with
// a short fixed set of choices gets a button for each; any other tool gets one
// button that starts the call for you.
function showTools() {
  for (const tool of tools) {
    const group = document.createElement("span");
    group.className = "tool";
    const [first] = tool.parameters;
    const button = (label, fill) => {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = label;
      b.dataset.fill = fill;
      b.title = `${tool.description} Example: ${tool.example}`;
      group.appendChild(b);
    };
    if (first && !first.many) {
      const name = document.createElement("code");
      name.textContent = tool.name;
      group.appendChild(name);
      for (const choice of first.choices) button(choice, `${tool.name} ${choice}`);
    } else {
      button(tool.name, first ? `${tool.name} ` : tool.name);
    }
    $("tools").appendChild(group);
  }
}

// Reads a typed line as a tool call, using the tool's own list of parameters.
function readCall(line) {
  const [name, ...rest] = line.replaceAll("\u2019", "'").trim().split(/\s+/).filter(Boolean);
  if (name === undefined) return null;
  const [first] = tools.find((tool) => tool.name === name.toLowerCase())?.parameters ?? [];
  if (!first) return { name, args: {} };
  return { name, args: { [first.name]: first.many ? rest : rest[0] } };
}

$("command").addEventListener("submit", (event) => {
  event.preventDefault();
  const call = readCall($("input").value);
  if (call === null) return;
  $("input").value = "";
  const entry = game.call(call.name, call.args);
  $("log").querySelector(".empty")?.remove();
  $("log").appendChild(entryElement(entry));
  $("log").scrollTop = $("log").scrollHeight;
  if (!entry.ok) return;
  if (entry.tool === "submit" && game.stats().solved) enqueue(congratulate);
  if (entry.tool === "turn") enqueue(() => cube.turn(entry.applied));
  else if (entry.tool === "rotate_view") enqueue(() => cube.moveCamera(entry.camera));
});

// Choosing a tool puts it in the box; Enter still sends it.
$("tools").addEventListener("click", (event) => {
  const fill = event.target.dataset.fill;
  if (fill === undefined) return;
  $("input").value = fill;
  $("input").focus();
});

function nextCube() {
  chain = Promise.resolve();
  newGame(Number($("level").value));
  $("input").focus();
}

// Shown once the last turn has been drawn, so you see the solved cube first.
function congratulate() {
  const { moves, elapsed } = game.stats();
  const level = Number($("level").value);
  $("congrats-detail").textContent = `You solved the ${level}-turn cube in ${moves} move${moves === 1 ? "" : "s"} and ${elapsed.toFixed(1)} seconds. `
    + "Choose Next cube to go on.";
  $("congrats").hidden = false;
}

$("new").addEventListener("submit", (event) => {
  event.preventDefault();
  nextCube();
});
$("congrats").addEventListener("click", () => { $("congrats").hidden = true; });

// The moves, the clock and the result under the cube, kept up to date.
setInterval(() => showNumbers(game.stats(), game.stats().elapsed), 100);

// You start on a level picked at random, and can change it.
showTools();
$("level").value = ladder[Math.floor(Math.random() * ladder.length)].level;
newGame(Number($("level").value));
