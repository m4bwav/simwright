// How many hens do we need so that we never run out of eggs?
// Run it with: node hens.js SEED HENS [TRACE.CSV]

const [seed, hens] = process.argv.slice(2, 4).map(Number);
const DAYS = 365;
const FRIDGE = 40; // more eggs than this do not fit

// Math.random() takes no seed, so this stands in for it.
let state = seed;
function random() {
  state = (state + 0x6d2b79f5) | 0;
  let t = Math.imul(state ^ (state >>> 15), 1 | state);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}

let eggs = 18; // on the first of January
let fewest = eggs;
let empty = 0; // days on which there were not enough eggs
const rows = ["day,eggs,laid,eaten,thrown"];

for (let day = 1; day <= DAYS; day++) {
  // Hens lay less in winter: 35 of 100 on the shortest day, 85 of 100 on the longest.
  const chance = 0.6 - 0.25 * Math.cos((2 * Math.PI * (day + 10)) / 365);
  let laid = 0;
  for (let h = 0; h < hens; h++) {
    if (random() < chance) laid++;
  }
  const thrown = Math.max(0, eggs + laid - FRIDGE);

  // We eat 1 to 3 eggs a day, and 4 to 6 at the weekend.
  const weekend = day % 7 === 6 || day % 7 === 0;
  const want = (weekend ? 4 : 1) + Math.floor(random() * 3);
  const eaten = Math.min(want, eggs + laid - thrown);
  if (eaten < want) empty++;

  eggs += laid - thrown - eaten;
  fewest = Math.min(fewest, eggs);
  rows.push([day, eggs, laid, eaten, thrown].join(","));
}

if (process.argv[4]) require("fs").writeFileSync(process.argv[4], rows.join("\n") + "\n");
console.log(JSON.stringify({ hens, empty_days: empty, fewest_eggs: fewest }));
