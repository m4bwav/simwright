// Aphids on the leaves, and the ladybirds that eat them. Numbers are per branch.
export function scout(cfg, plan, state, day, today) {
  const p = cfg.pests;
  if (day % p.every || today.season === "winter") return; // everything sleeps in winter

  const eaten = p.appetite * state.aphids * state.ladybirds;
  const births = p.growth * plan.netGrowth * state.aphids * (1 - state.aphids / p.crowded);
  const fallen = p.fall * state.aphids; // rain, wind and old age
  const hatched = p.hatch * eaten - p.ladybirdDeaths * state.ladybirds;
  state.aphids = Math.max(0, state.aphids + p.every * (births + p.arrive * plan.netArrive - fallen - eaten));
  state.ladybirds = Math.max(0, state.ladybirds + p.every * hatched);
  if (state.ladybirds < p.fewest) state.ladybirds = 0; // too few to find each other

  if (plan.sprayAbove && state.aphids > plan.sprayAbove) {
    state.aphids *= 1 - p.sprayKills;
    state.money -= cfg.costs.spray;
    state.sprays += 1;
  }
}
