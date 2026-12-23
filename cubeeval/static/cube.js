// The 3x3 cube's rules, for the browser. This mirrors cubeeval/cube.py, and
// tests/test_browser.py checks the two give the same cube after the same moves.
//
// The cube sits in 3D space: x is right, y is up, z is toward the viewer. It
// is stored as its 54 stickers. The state string lists the faces in the order
// U R F D L B, nine letters each, read as on an unfolded cube.

const FACES = {
  U: [0, 1, 0], R: [1, 0, 0], F: [0, 0, 1],
  D: [0, -1, 0], L: [-1, 0, 0], B: [0, 0, -1],
};
const COLORS = { U: "W", R: "R", F: "G", D: "Y", L: "O", B: "B" };
const ORDER = "URFDLB";
const FRAMES = {
  U: [[1, 0, 0], [0, 0, 1]],
  R: [[0, 0, -1], [0, -1, 0]],
  F: [[1, 0, 0], [0, -1, 0]],
  D: [[1, 0, 0], [0, 0, -1]],
  L: [[0, 0, 1], [0, -1, 0]],
  B: [[-1, 0, 0], [0, -1, 0]],
};
const OPPOSITE = { U: "D", D: "U", L: "R", R: "L", F: "B", B: "F" };

// The four side faces in the order the camera meets them when it moves right.
const SIDE_FACES = "FRBL";

export const MOVES = [...ORDER].flatMap((face) => ["", "'", "2"].map((suffix) => face + suffix));
export const SOLVED = [...ORDER].map((face) => COLORS[face].repeat(9)).join("");

const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
// A quarter turn clockwise, as seen looking straight at the face.
const turned = (v, axis) => {
  const along = dot(axis, v);
  const side = cross(axis, v);
  return [axis[0] * along - side[0], axis[1] * along - side[1], axis[2] * along - side[2]];
};
const key = (position, facing) => `${position}|${facing}`;

// Where each of the 54 letters of the state string sits on the cube.
const PLACES = [];
for (const face of ORDER) {
  const facing = FACES[face];
  const [right, down] = FRAMES[face];
  for (let row = 0; row < 3; row++) {
    for (let column = 0; column < 3; column++) {
      const position = [0, 1, 2].map((i) => facing[i] + (column - 1) * right[i] + (row - 1) * down[i]);
      PLACES.push({ position, facing });
    }
  }
}

// The cube after these moves, starting from the given state.
export function applyMoves(state, moves) {
  let stickers = PLACES.map((place, index) => ({ ...place, color: state[index] }));
  for (const move of moves) {
    const axis = FACES[move[0]];
    const quarterTurns = { "": 1, 2: 2, "'": 3 }[move.slice(1)];
    for (let turn = 0; turn < quarterTurns; turn++) {
      stickers = stickers.map((sticker) => (dot(sticker.position, axis) === 1
        ? { position: turned(sticker.position, axis), facing: turned(sticker.facing, axis), color: sticker.color }
        : sticker));
    }
  }
  const colors = new Map(stickers.map((sticker) => [key(sticker.position, sticker.facing), sticker.color]));
  return PLACES.map((place) => colors.get(key(place.position, place.facing))).join("");
}

// A move named from the current view, translated into the cube's own face
// names. turnSide counts how many steps right the camera has moved.
export function cubeMove(move, turnSide) {
  const at = SIDE_FACES.indexOf(move[0]);
  return at < 0 ? move : SIDE_FACES[(at + turnSide) % 4] + move.slice(1);
}

// Random face turns with no turn that plainly undoes or merges with an
// earlier one: a face is never turned twice in a row, and never again
// straight after its opposite face.
export function randomScramble(length, random = Math.random) {
  const pick = (choices) => choices[Math.floor(random() * choices.length)];
  const moves = [];
  while (moves.length < length) {
    const face = pick([...ORDER]);
    const last = moves[moves.length - 1]?.[0];
    const before = moves[moves.length - 2]?.[0];
    if (face === last || (face === before && OPPOSITE[face] === last)) continue;
    moves.push(face + pick(["", "'", "2"]));
  }
  return moves;
}
