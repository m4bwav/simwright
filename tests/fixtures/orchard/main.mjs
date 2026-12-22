// Compare the aphid plans. node main.mjs [--plan A] [--seeds 5]
import { readFileSync } from "node:fs";
import { Rng } from "./rng.mjs";
import { weather } from "./weather.mjs";
import { scout } from "./pests.mjs";
import { grow, windfalls } from "./trees.mjs";
import { market, cider, bills } from "./shop.mjs";

const load = name => JSON.parse(readFileSync(new URL(name, import.meta.url)));

export function simulate(cfg, plan, seed) {
  const rng = new Rng(seed);
  const state = { ...cfg.start, ladybirds: plan.ladybirds, crates: 0, picked: 0, sold: 0, lost: 0, sprays: 0 };
  state.money -= plan.setup;
  for (let day = 0; day < cfg.years * cfg.yearDays; day++) {
    const today = weather(cfg, day, rng);
    scout(cfg, plan, state, day, today);
    grow(cfg, state, today);
    windfalls(cfg, state, today, rng);
    cider(cfg, plan, state, day);
    market(cfg, plan, state, day);
    bills(cfg, plan, state, day);
  }
  return { money: Math.round(state.money), picked: Math.round(state.picked), aphids: +state.aphids.toFixed(1), ladybirds: +state.ladybirds.toFixed(2) };
}

const args = Object.fromEntries(process.argv.slice(2).join(" ").split("--").filter(Boolean).map(x => x.trim().split(" ")));
const cfg = load("config.json"), plans = load("plans.json");
for (const [name, plan] of Object.entries(plans)) {
  if (args.plan && args.plan !== name) continue;
  const runs = Array.from({ length: Number(args.seeds ?? 5) }, (_, i) => simulate(cfg, plan, i + 1));
  const mean = Object.fromEntries(Object.keys(runs[0]).map(k => [k, +(runs.reduce((a, r) => a + r[k], 0) / runs.length).toFixed(1)]));
  console.log(name, plan.label, JSON.stringify(mean));
}
