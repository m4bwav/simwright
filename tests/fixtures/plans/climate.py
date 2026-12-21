"""Outside temperature and the warmth of the houses."""

STEPS_PER_DAY = 24


def outside(cfg, day, rng):
    heat = cfg["heat"]
    winter = day % cfg["year_days"] >= cfg["year_days"] - cfg["winter_days"]
    base = heat["outside_winter"] if winter else heat["outside_rest"]
    return base + rng.gauss(0, 3)


def warm_houses(cfg, plan, state, out):
    """Run the stoves for one day. Returns the number of hours that were too cold."""
    heat, cold_hours = cfg["heat"], 0
    temp = state["house_temp"]
    dt = 24 / STEPS_PER_DAY
    for _ in range(STEPS_PER_DAY):
        want = heat["target"] - temp
        power = plan["stove"] * want if want > 0 and state["wood"] > 0 else 0.0
        burned = min(state["wood"], power * heat["fuel_per_degree"] * dt)
        state["wood"] -= burned
        state["burned"] += burned
        temp += dt * (heat["stove_gain"] * power - heat["leak"] * (temp - out))
        if temp < heat["cold_limit"]:
            cold_hours += dt
    state["house_temp"] = temp
    return cold_hours
