// Reads the site's database: the models, and every cube a model played.
// The pages only ever read; the benchmark does the writing.
import { BASE } from "./shared.js";

export const site = await fetch(`${BASE}/api/site.json`).then((response) => response.json());

const PAGE = 1000;

// Every row of a table that matches the query, however many there are.
export async function rows(table, query) {
  const found = [];
  for (;;) {
    const response = await fetch(`${site.database.url}/rest/v1/${table}?${query}&offset=${found.length}&limit=${PAGE}`,
      { headers: { apikey: site.database.key } });
    if (!response.ok) throw new Error(`The database did not answer for ${table}: ${response.status}`);
    const page = await response.json();
    found.push(...page);
    if (page.length < PAGE) return found;
  }
}

// What the pages need about a cube, without the long record of what the model said and did.
const CUBE = "id,model,ladder,cube,level,started,solved,submitted,moves,looks,seconds,tokens_in,tokens_out";

// The models by name, and every cube played under the current rules, in the order played.
export async function loadRuns() {
  const [models, cubes] = await Promise.all([
    rows("models", "select=*"),
    rows("model_runs", `select=${CUBE}&rules_version=eq.${site.rules_version}&order=ladder,cube`),
  ]);
  return { models: new Map(models.map((model) => [model.name, model])), cubes };
}

// One cube's full record, for the replay. Null when there is no such cube.
export async function loadRecord(id) {
  const [row] = await rows("model_runs", `select=record&id=eq.${encodeURIComponent(id)}`);
  return row ? row.record : null;
}

// Keep a person's attempt. Anyone may add one; nobody can read them back from the site.
export async function saveHumanRun(attempt) {
  const response = await fetch(`${site.database.url}/rest/v1/human_runs`, {
    method: "POST",
    headers: { apikey: site.database.key, "Content-Type": "application/json", Prefer: "return=minimal" },
    body: JSON.stringify(attempt),
  });
  if (!response.ok) throw new Error(`The attempt was not saved: ${response.status}`);
}

// The average of everyone who played, one entry per level.
export function loadHumanLevels() {
  return rows("human_levels", "select=*&order=level");
}

// Where a cube's replay, or a model's list of cubes, is found on the Watch page.
export function watchLink(model, run) {
  const query = new URLSearchParams(run ? { model, run } : { model });
  return `${BASE}/watch/?${query}`;
}
