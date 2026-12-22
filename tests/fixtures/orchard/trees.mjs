// Fruit. Trees fill crates in spring and summer; sticky, curled leaves make less of it.
export function grow(cfg, state, today) {
  if (today.season !== "spring" && today.season !== "summer") return;
  const t = cfg.trees;
  const warmth = Math.max(0, Math.min(1.2, today.temp / t.bestTemp));
  const leaves = 1 / (1 + (state.aphids / t.halfDamage) ** 2);
  const crates = t.cratesPerDay * warmth * leaves;
  state.crates += crates;
  state.picked += crates;
}

// On a windy day some of the stacked fruit is bruised.
export function windfalls(cfg, state, today, rng) {
  if (!today.wind) return;
  const bruised = state.crates * cfg.trees.bruise * rng.next();
  state.crates -= bruised;
  state.lost += bruised;
}
