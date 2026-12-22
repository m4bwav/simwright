// The flows template in JavaScript: a fish stock that grows, is caught and feeds a store. Same rules, same settings.
// --fault plants one fault for the tests.
import { writeFileSync } from "node:fs";

const given = Object.fromEntries(process.argv.slice(2).join(" ").split("--").filter(Boolean).map(x => x.trim().split(" ")));
const num = (name, other) => name in given ? Number(given[name]) : other;
const p = { r: 0.8, room: 1000, need: 120, harvest: num("harvest", 0.25), noise: num("noise", 0.1), years: num("years", 60), dt: num("dt", 0.25) };

let a = num("seed", 1) >>> 0;
const seeded = () => {
  a = (a + 0x6D2B79F5) | 0;
  let t = Math.imul(a ^ (a >>> 15), 1 | a);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
const random = given.fault === "unseeded" ? Math.random : seeded;
const gauss = () => Math.sqrt(-2 * Math.log(1 - random())) * Math.cos(2 * Math.PI * random());
const weather = Array.from({ length: Math.floor(p.years) + 1 }, () => Math.max(0, 1 + p.noise * gauss()));

const flows = (s, w) => ({
  growth: p.r * w * s.fish * (1 - s.fish / p.room), catch: p.harvest * s.fish,
  landed: p.harvest * s.fish, eaten: Math.min(p.need, 4 * s.store),
});
const shift = (s, k, h) => ({ fish: s.fish + h * (k.growth - k.catch), store: s.store + h * (k.landed - k.eaten) });

let s = { fish: 400, store: 50 };
const rows = ["time,fish,store,growth,catch,landed,eaten"];
const steps = Math.round(p.years / p.dt), h = p.dt;
for (let i = 0; i < steps; i++) {
  const w = weather[Math.floor(i * h)];
  const k1 = flows(s, w), k2 = flows(shift(s, k1, h / 2), w), k3 = flows(shift(s, k2, h / 2), w), k4 = flows(shift(s, k3, h), w);
  const k = Object.fromEntries(Object.keys(k1).map(n => [n, (k1[n] + 2 * k2[n] + 2 * k3[n] + k4[n]) / 6]));
  s = shift(s, k, h);
  if (given.fault === "leak" && i === 6) s.store += 24;
  const cells = [(i + 1) * h, s.fish, s.store, h * k.growth, h * k.catch, h * k.landed, h * k.eaten];
  if (given.fault === "nan" && i === 6) cells[1] = NaN;
  if (given.fault === "infinity" && i === 6) cells[1] = Infinity;
  rows.push(cells.map(x => given.fault === "comma" ? String(x).replace(".", ",") : x).join(","));
}
if (given.trace) writeFileSync(given.trace, rows.join("\n") + "\n");
console.log(JSON.stringify({ fish: given.fault === "null" ? NaN : s.fish, store: given.fault === "nullstore" ? NaN : s.store }));
