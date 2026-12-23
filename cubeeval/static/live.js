// The Live page: a model's attempt as it happens. It draws whatever the
// server says happened, and takes the pictures the look tool hands back.
import { createCube, entryElement, showNumbers, START_VIEW } from "./shared.js";

const $ = (id) => document.getElementById(id);
// While the model is waiting for a picture, turns and camera moves still to be
// drawn are shown at once, so the picture never waits on an animation. A model
// that makes a hundred turns and then looks gets its picture straight away.
let picturesWaiting = 0;
const cube = createCube($("player"), () => (picturesWaiting ? 1000 : 1));
let clock = { stats: null, since: performance.now() };

// Events are handled strictly one after another, so a picture is never taken
// while an earlier turn is still being drawn.
let chain = Promise.resolve();
const enqueue = (work) => { chain = chain.then(work).catch((error) => console.error(error)); };

new EventSource("/api/events").onmessage = (message) => {
  const event = JSON.parse(message.data);
  if (event.type === "snapshot") picturesWaiting += 1;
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
    $("playing").textContent = `${session.player} is playing`;
    $("log").replaceChildren();
    session.log.forEach(addEntry);
    if (session.log.length === 0) {
      const waiting = document.createElement("li");
      waiting.className = "empty";
      waiting.textContent = "Waiting for the model's first reply.";
      $("log").appendChild(waiting);
    }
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
    try {
      const { image, pattern } = await cube.picture(camera);
      await post("/api/snapshot", { id, image, pattern });
    } finally {
      picturesWaiting -= 1;
    }
  },
};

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
