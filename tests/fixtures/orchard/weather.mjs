// The calendar and the weather. A year is four seasons of equal length.
const SEASONS = ["spring", "summer", "autumn", "winter"];

export const seasonOf = (cfg, day) => SEASONS[Math.floor((day % cfg.yearDays) / (cfg.yearDays / 4))];

export function weather(cfg, day, rng) {
  const season = seasonOf(cfg, day);
  const temp = cfg.weather.temperature[season] + rng.gauss() * cfg.weather.spread;
  return { season, temp, wind: rng.next() < cfg.weather.windy };
}
