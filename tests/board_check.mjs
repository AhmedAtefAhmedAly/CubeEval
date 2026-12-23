// Works out a leaderboard from the cubes given on standard input and prints it,
// so the page's ranking can be tested without a browser.
import { leaderboard } from "../cubeeval/static/board.js";

let text = "";
for await (const chunk of process.stdin) text += chunk;
const { models, cubes } = JSON.parse(text);
console.log(JSON.stringify(leaderboard(new Map(models.map((model) => [model.name, model])), cubes)));
