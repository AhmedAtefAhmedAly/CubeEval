// What every page with a cube on it shares: the cube itself and the list of
// what the player said and did. The cube is the cubing.js twisty player,
// loaded from cdn.cubing.net (needs an internet connection).
import { TwistyPlayer } from "https://cdn.cubing.net/v0/js/cubing/twisty";

const PICTURE_SIZE = 512;
const PICTURE_BACKGROUND = "#8a8f98";
const MOVE_MS = 380;
const VIEW_MS = 450;

export const START_VIEW = { latitude: 35, longitude: 45 };

// Where the site lives. It is empty on your own computer and a folder name
// such as /CubeEval when the site is hosted inside one, so every link and
// request is built from it.
export const BASE = new URL(".", import.meta.url).pathname.replace(/\/$/, "");
export const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

// Browsers stop drawing frames in a tab that is not in view. The timer keeps
// the page working there, so a picture can still be taken.
const nextFrame = () => new Promise((done) => {
  const fallback = setTimeout(done, 60);
  requestAnimationFrame(() => { clearTimeout(fallback); done(); });
});

// Puts a cube inside the given element and returns the ways to drive it.
// speed is a function, so a page can change how fast things move at any time.
export function createCube(host, speed = () => 1) {
  const player = new TwistyPlayer({
    puzzle: "3x3x3",
    hintFacelets: "none",
    backView: "none",
    background: "none",
    controlPanel: "none",
  });
  player.experimentalDragInput = "none";
  player.cameraLatitudeLimit = 90;
  host.appendChild(player);

  let moves = [];
  let camera = { ...START_VIEW };
  // Raised whenever the cube is set afresh, so a turn or camera move that is
  // still being drawn stops instead of carrying on over the new cube.
  let generation = 0;

  function setCamera(view) {
    camera = { ...view };
    player.cameraLatitude = view.latitude;
    player.cameraLongitude = view.longitude;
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

  return {
    // Show a cube that had this scramble and then these moves, with no animation.
    set(scramble, movesSoFar, view) {
      generation += 1;
      moves = [...movesSoFar];
      player.experimentalSetupAlg = scramble.join(" ");
      player.alg = moves.join(" ");
      player.jumpToEnd();
      setCamera(view);
    },

    async turn(applied) {
      const mine = generation;
      for (const move of applied) {
        if (mine !== generation) return;
        moves.push(move);
        player.tempoScale = speed();
        player.experimentalAddMove(move);
        await sleep(MOVE_MS / speed());
      }
    },

    async moveCamera(target) {
      const from = { ...camera };
      const turn = ((target.longitude - from.longitude + 540) % 360) - 180;
      const tilt = target.latitude - from.latitude;
      const start = performance.now();
      const mine = generation;
      for (;;) {
        if (mine !== generation) return;
        const t = Math.min(1, (performance.now() - start) / (VIEW_MS / speed()));
        const eased = t * t * (3 - 2 * t);
        player.cameraLatitude = from.latitude + tilt * eased;
        player.cameraLongitude = from.longitude + turn * eased;
        if (t === 1) break;
        await nextFrame();
      }
      setCamera(target);
    },

    // A picture of the cube as it stands, from the given view, with the
    // on-screen cube's own account of its state.
    async picture(view) {
      player.alg = moves.join(" ");
      player.jumpToEnd();
      setCamera(view);
      await sleep(150);
      await nextFrame();
      const raw = await player.experimentalScreenshot({ width: PICTURE_SIZE, height: PICTURE_SIZE });
      const pattern = (await player.experimentalModel.currentPattern.get()).patternData;
      return { image: await onBackground(raw), pattern };
    },
  };
}

// One line of the list: something the player said, its reasoning, why the
// attempt ended, or a tool call with its reply and picture.
export function entryElement(entry, picture = entry.image) {
  const item = document.createElement("li");
  if (entry.kind !== "call") {
    item.className = entry.kind;
    item.textContent = entry.text;
    return item;
  }
  if (!entry.ok) item.className = "failed";

  const call = document.createElement("div");
  call.className = "call";
  const detail = Object.values(entry.args).flat().join(" ");
  call.textContent = `${entry.tool} ${detail}`.trim();

  const reply = document.createElement("div");
  reply.className = "reply";
  reply.textContent = entry.text;

  item.append(call, reply);
  if (typeof picture === "string") {
    const image = document.createElement("img");
    image.src = picture;
    image.alt = "The picture returned by look";
    item.appendChild(image);
  }
  return item;
}

// Moves, looks, time and the final result under the cube.
// A maker's logo, from the lobe-icons set (MIT licence). icon is its name there.
export function logoElement(icon) {
  const image = document.createElement("img");
  image.className = "logo";
  image.src = `https://unpkg.com/@lobehub/icons-static-svg@1.107.0/icons/${icon}.svg`;
  image.alt = "";
  image.width = image.height = 18;
  return image;
}

export function showNumbers(stats, seconds = stats.elapsed) {
  const $ = (id) => document.getElementById(id);
  $("moves").textContent = stats.moves;
  if ($("looks")) $("looks").textContent = stats.looks;
  $("time").textContent = seconds.toFixed(1);
  const status = $("status");
  const ending = stats.submitted ? "" : " (no submit)";
  status.className = "status" + (stats.finished ? (stats.solved ? " solved" : " unsolved") : "");
  status.textContent = stats.finished ? (stats.solved ? "Solved" : "Not solved") + ending : "";
}
