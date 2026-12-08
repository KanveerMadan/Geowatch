# FLOOD_30M_PLAN.md: owner decisions made after the lock

`FLOOD_30M_PLAN.md` is sealed by the `flood-30m-lock` tag (its SHA-256 is in `validation/v30m/lock.json`, and the
evaluator refuses to score if it changes). Owner decisions made after the lock are therefore committed here first,
with their time, and copied word for word into the plan's §8 decisions log after the last score, before the
`flood-30m-results` tag.

- **2026-12-08, power rule (owner change, the same as the 5 Dec v2.1 power rule; made before any affected score:
  only river's no-score record existed, and no type had been scored).** The battery pause is removed: heavy work
  runs on battery at any charge until the Mac shuts down, and resumes when it is back on. The memory and disk
  guards and caffeinate stay. `validation/guard.py` is not edited (its hash is sealed by the v1 and v2 locks); as
  in v2.1, the pause is bypassed with `validation.v21.protocol.no_battery_pause()`, which every 30 m job calls
  through a launcher before running the sealed 30 m module unchanged. The plan's §1 rule 3 line "On battery,
  pause below 20% and resume above 30%" no longer applies.
