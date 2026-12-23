// The live cube page. It draws whatever the server says happened, and takes
// the pictures the look tool hands back.
import { createCube, entryElement, showNumbers, START_VIEW } from "./shared.js";

const $ = (id) => document.getElementById(id);
const cube = createCube($("player"));

let tools = [];
let person = true;
let clock = { stats: null, since: performance.now() };

// Events are handled strictly one after another, so a picture is never taken
// while an earlier turn is still being drawn.
let chain = Promise.resolve();
const enqueue = (work) => { chain = chain.then(work).catch((error) => console.error(error)); };

new EventSource("/api/events").onmessage = (message) => {
  const event = JSON.parse(message.data);
  enqueue(() => handlers[event.type](event));
};

// Take one picture as soon as the cube is drawn, then tell the server the page
// is ready. A model's attempt does not start before this.
enqueue(async () => {
  await cube.picture(START_VIEW);
  await post("/api/ready", {});
});

const handlers = {
  async sync({ session }) {
    cube.set(session.scramble, session.moves, session.camera);
    tools = session.tools;
    person = session.person;
    showTools();
    // A model's attempt is for watching: nothing on the page can interfere with it.
    for (const id of ["new", "tools", "command"]) $(id).hidden = !person;
    $("playing").hidden = person;
    $("playing").textContent = person ? "" : `${session.player} is playing`;
    $("looks-stat").hidden = !tools.some((tool) => tool.name === "look");
    $("log").replaceChildren();
    session.log.forEach(addEntry);
    if (session.log.length === 0) showEmpty();
    showStats(session.stats);
  },

  async entry({ entry }) {
    addEntry(entry);
    showStats(entry.stats);
    if (entry.kind !== "call" || !entry.ok) return;
    if (entry.tool === "turn") await cube.turn(entry.applied);
    else if (entry.tool === "rotate_view") await cube.moveCamera(entry.camera);
  },

  async snapshot({ id, camera }) {
    const { image, pattern } = await cube.picture(camera);
    await post("/api/snapshot", { id, image, pattern });
  },
};

// The tool row is built from the same tool list a model is given. A tool with
// a short fixed set of choices gets a button for each; any other tool gets one
// button that starts the call for you.
function showTools() {
  const row = $("tools");
  row.replaceChildren();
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
    row.appendChild(group);
  }
}

// Reads a typed line as a tool call, using the tool's own list of parameters.
function readCall(line) {
  const [name, ...rest] = line.replaceAll("\u2019", "'").trim().split(/\s+/).filter(Boolean);
  if (name === undefined) return null;
  const [first] = tools.find((tool) => tool.name === name.toLowerCase())?.parameters ?? [];
  if (!first) return { tool: name, args: {} };
  return { tool: name, args: { [first.name]: first.many ? rest : rest[0] } };
}

function showEmpty() {
  const item = document.createElement("li");
  item.className = "empty";
  item.textContent = person
    ? "Type a tool call below to begin. The clock starts on your first call."
    : "Waiting for the model's first reply.";
  $("log").appendChild(item);
}

function addEntry(entry) {
  const log = $("log");
  log.querySelector(".empty")?.remove();
  log.appendChild(entryElement(entry));
  log.scrollTop = log.scrollHeight;
}

// The clock keeps ticking on the page between updates from the server.
function showStats(stats) {
  clock = { stats, since: performance.now() };
  drawClock();
}

function drawClock() {
  if (clock.stats === null) return;
  const extra = clock.stats.running ? (performance.now() - clock.since) / 1000 : 0;
  showNumbers(clock.stats, clock.stats.elapsed + extra);
}
setInterval(drawClock, 100);

function post(path, body) {
  return fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

$("command").addEventListener("submit", (event) => {
  event.preventDefault();
  const call = readCall($("input").value);
  if (call === null) return;
  $("input").value = "";
  post("/api/tool", call);
});

// Choosing a tool puts it in the box; Enter still sends it.
$("tools").addEventListener("click", (event) => {
  const fill = event.target.dataset.fill;
  if (fill === undefined) return;
  $("input").value = fill;
  $("input").focus();
});

$("new").addEventListener("submit", (event) => {
  event.preventDefault();
  post("/api/new", { length: Number($("length").value) });
  $("input").focus();
});
