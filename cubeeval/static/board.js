// Works out the leaderboard from the cubes the models played.

const average = (values) => {
  const known = values.filter((value) => value !== null && value !== undefined);
  return known.length ? known.reduce((sum, value) => sum + value, 0) / known.length : null;
};
const rounded = (value, places = 1) => (value === null ? null : Number(value.toFixed(places)));

// What a cube cost in US dollars, or null when its tokens or the model's price are not known.
export function cost(cube, model) {
  if (!model || model.price_in === null || model.price_out === null || cube.tokens_in === null) return null;
  return (cube.tokens_in * model.price_in + cube.tokens_out * model.price_out) / 1_000_000;
}

// Every model's standing, best first. models is a Map by name; cubes are rows
// of model_runs. A model is judged on its most recent climb of the ladder.
// Models are ranked by the highest level they solved, then by fewer cubes
// needed to get there, then by fewer moves on the cubes they solved.
export function leaderboard(models, cubes) {
  const climbs = new Map();
  for (const cube of cubes) {
    const latest = climbs.get(cube.model);
    if (!latest || cube.ladder > latest[0].ladder) climbs.set(cube.model, [cube]);
    else if (cube.ladder === latest[0].ladder) latest.push(cube);
  }
  const board = [];
  for (const [name, played] of climbs) {
    played.sort((a, b) => a.cube - b.cube);
    const model = models.get(name);
    const solved = played.filter((cube) => cube.solved);
    const levels = [...new Set(played.map((cube) => cube.level))].sort((a, b) => a - b).map((level) => {
      const here = played.filter((cube) => cube.level === level);
      const won = here.filter((cube) => cube.solved);
      return {
        level,
        solved: won.length,
        tried: here.length,
        moves_when_solved: rounded(average(won.map((cube) => cube.moves))),
        looks: rounded(average(here.map((cube) => cube.looks))),
        cost: rounded(average(here.map((cube) => cost(cube, model))), 4),
        cubes: here.map(({ id, solved, submitted }) => ({ id, solved, submitted })),
      };
    });
    board.push({
      name,
      label: model?.label ?? name,
      logo: model?.logo ?? null,
      size: model?.size ?? null,
      open: model?.open ?? null,
      highest: Math.max(0, ...solved.map((cube) => cube.level)),
      solved: solved.length,
      cubes: played.length,
      levels,
      moves_when_solved: rounded(average(solved.map((cube) => cube.moves))),
    });
  }
  return board.sort((a, b) => b.highest - a.highest
    || (a.highest ? a.cubes - b.cubes : 0)
    || (a.moves_when_solved ?? Infinity) - (b.moves_when_solved ?? Infinity)
    || a.label.localeCompare(b.label));
}
