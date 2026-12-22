// The live cube page. It draws whatever the server says happened, and takes
// the pictures the look tool hands back. The cube itself is the cubing.js
// twisty player, loaded from cdn.cubing.net (needs an internet connection).
import { TwistyPlayer } from "https://cdn.cubing.net/v0/js/cubing/twisty";

const PICTURE_SIZE = 512;
const PICTURE_BACKGROUND = "#8a8f98";
const MOVE_MS = 380;
const VIEW_MS = 450;

const $ = (id) => document.getElementById(id);
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));
// Browsers stop drawing frames in a tab that is not in view. The timer keeps
// the page working there, so a picture can still be taken.
const nextFrame = () => new Promise((done) => {
  const fallback = setTimeout(done, 60);
  requestAnimationFrame(() => { clearTimeout(fallback); done(); });
});

const player = new TwistyPlayer({
  puzzle: "3x3x3",
  hintFacelets: "none",
  backView: "none",
  background: "none",
  controlPanel: "none",
});
player.experimentalDragInput = "none";
player.cameraLatitudeLimit = 90;
$("player").appendChild(player);

let moves = [];
let camera = { latitude: 35, longitude: 45 };
let clock = { elapsed: 0, running: false, since: performance.now() };

// Events are handled strictly one after another, so a picture is never taken
// while an earlier turn is still being drawn.
let chain = Promise.resolve();
const enqueue = (work) => { chain = chain.then(work).catch((error) => console.error(error)); };

new EventSource("/api/events").onmessage = (message) => {
  const event = JSON.parse(message.data);
  enqueue(() => handlers[event.type](event));
};

const handlers = {
  async sync({ session }) {
    moves = [...session.moves];
    player.experimentalSetupAlg = session.scramble.join(" ");
    player.alg = moves.join(" ");
    player.jumpToEnd();
    setCamera(session.camera);
    $("looks-stat").hidden = !session.tools.includes("look");
    $("log").replaceChildren();
    session.log.forEach(addEntry);
    if (session.log.length === 0) showEmpty();
    showStats(session.stats);
  },

  async entry({ entry }) {
    addEntry(entry);
    showStats(entry.stats);
    if (!entry.ok) return;
    if (entry.tool === "turn") {
      for (const move of entry.applied) {
        moves.push(move);
        player.experimentalAddMove(move);
        await sleep(MOVE_MS);
      }
    } else if (entry.tool === "rotate_view") {
      await moveCamera(entry.camera);
    }
  },

  async snapshot({ id, camera: view }) {
    player.alg = moves.join(" ");
    player.jumpToEnd();
    setCamera(view);
    await sleep(150);
    await nextFrame();
    const raw = await player.experimentalScreenshot({ width: PICTURE_SIZE, height: PICTURE_SIZE });
    const pattern = (await player.experimentalModel.currentPattern.get()).patternData;
    const image = await onBackground(raw);
    await post("/api/snapshot", { id, image, pattern });
  },
};

function setCamera(view) {
  camera = { ...view };
  player.cameraLatitude = view.latitude;
  player.cameraLongitude = view.longitude;
}

async function moveCamera(target) {
  const from = { ...camera };
  const turn = ((target.longitude - from.longitude + 540) % 360) - 180;
  const tilt = target.latitude - from.latitude;
  const start = performance.now();
  for (;;) {
    const t = Math.min(1, (performance.now() - start) / VIEW_MS);
    const eased = t * t * (3 - 2 * t);
    player.cameraLatitude = from.latitude + tilt * eased;
    player.cameraLongitude = from.longitude + turn * eased;
    if (t === 1) break;
    await nextFrame();
  }
  setCamera(target);
}

// The player's picture has a see-through background; give it a plain one so
// every model receives the same opaque image.
async function onBackground(dataUrl) {
  const picture = new Image();
  picture.src = dataUrl;
  await picture.decode();
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = PICTURE_SIZE;
  const context = canvas.getContext("2d");
  context.fillStyle = PICTURE_BACKGROUND;
  context.fillRect(0, 0, PICTURE_SIZE, PICTURE_SIZE);
  context.drawImage(picture, 0, 0, PICTURE_SIZE, PICTURE_SIZE);
  return canvas.toDataURL("image/png");
}

function showEmpty() {
  const item = document.createElement("li");
  item.className = "empty";
  item.textContent = "Type a tool call below to begin. The clock starts on your first call.";
  $("log").appendChild(item);
}

function addEntry(entry) {
  const log = $("log");
  log.querySelector(".empty")?.remove();
  const item = document.createElement("li");
  if (!entry.ok) item.className = "failed";

  const call = document.createElement("div");
  call.className = "call";
  const detail = entry.tool === "turn" ? [].concat(entry.args.moves ?? []).join(" ") : entry.args.direction ?? "";
  call.textContent = `${entry.tool} ${detail}`.trim();

  const reply = document.createElement("div");
  reply.className = "reply";
  reply.textContent = entry.text;

  item.append(call, reply);
  if (entry.image) {
    const picture = document.createElement("img");
    picture.src = entry.image;
    picture.alt = "The picture returned by look";
    item.appendChild(picture);
  }
  log.appendChild(item);
  log.scrollTop = log.scrollHeight;
}

function showStats(stats) {
  $("moves").textContent = stats.moves;
  $("looks").textContent = stats.looks;
  clock = { elapsed: stats.elapsed, running: stats.running, since: performance.now() };
  const status = $("status");
  status.className = "status" + (stats.finished ? (stats.solved ? " solved" : " unsolved") : "");
  status.textContent = stats.finished ? (stats.solved ? "Solved" : "Not solved") : "";
  drawClock();
}

function drawClock() {
  const extra = clock.running ? (performance.now() - clock.since) / 1000 : 0;
  $("time").textContent = (clock.elapsed + extra).toFixed(1);
}
setInterval(drawClock, 100);

function post(path, body) {
  return fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

$("command").addEventListener("submit", (event) => {
  event.preventDefault();
  const words = $("input").value.replaceAll("\u2019", "'").trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return;
  const [tool, ...rest] = words;
  const args = tool === "turn" ? { moves: rest } : tool === "rotate_view" ? { direction: rest[0] } : {};
  $("input").value = "";
  post("/api/tool", { tool, args });
});

// Choosing a tool puts it in the box; Enter still sends it.
document.querySelector(".tools").addEventListener("click", (event) => {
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
