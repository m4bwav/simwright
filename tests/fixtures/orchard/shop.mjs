// Everything that moves money.
import { seasonOf } from "./weather.mjs";

// The cider maker calls every few days and takes a share of the crates.
export function cider(cfg, plan, state, day) {
  const c = cfg.cider;
  if (!plan.cider || day % c.every || state.crates < c.fewest) return;
  const crates = state.crates * c.share;
  state.money += crates * c.price;
  state.sold += crates;
}

// The rest goes to the autumn market, all on one day.
export function market(cfg, plan, state, day) {
  const last = seasonOf(cfg, day) === "autumn" && seasonOf(cfg, day + 1) === "winter";
  if (!last) return;
  state.money += state.crates * cfg.market.price * plan.quality;
  state.sold += state.crates;
  state.crates = 0;
}

export function bills(cfg, plan, state, day) {
  state.money -= cfg.costs.perDay;
  if (day % cfg.yearDays === 0) state.money -= plan.perYear;
}
