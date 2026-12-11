/*
 * The Flood tab, read from the result contract's `susceptibility` group. The server decides which flood types fit
 * the place and orders them by the strength of evidence (analysis/flood_display.py); here they become one headline
 * and up to two other options. A type that doesn't fit, or has no map, isn't shown.
 */
const PASSED = ['validated', 'validated_baseline']

const TYPES = {
  fluvial: { name: 'River', blurb: 'The river rising over its banks onto the low ground beside it.' },
  pluvial: { name: 'Surface water', blurb: 'Heavy rain collecting where it falls, because it can’t drain or soak in.' },
  waterlogging: { name: 'Waterlogging', blurb: 'Flat, low ground where water stands for days after rain.' },
  flash_flood: { name: 'Flash flood', blurb: 'Fast runoff down steep ground after intense rain.' },
  coastal: { name: 'Coastal', blurb: 'Sea water reaching low land near the shore in a storm.' },
  snowmelt_ice_jam: { name: 'Snowmelt', blurb: 'Rivers rising fast when snow melts.' },
  ice_jam: { name: 'Ice jam', blurb: 'Ice blocking a frozen river, so the water backs up behind it.' },
  debris_flow_glof: { name: 'Glacial lake outburst', blurb: 'Water rushing down the valley if a glacial lake bursts.' },
  embankment_dam_breach: { name: 'Dam failure' },
  tsunami: { name: 'Tsunami' },
}

export function floodName(key) {
  return TYPES[key]?.name ?? String(key).replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())
}

const and = (xs) => (xs.length < 2 ? xs.join('') : `${xs.slice(0, -1).join(', ')} and ${xs.at(-1)}`)

/** Short warnings (dam failure, tsunami), shown only where they apply. */
export function contextNotes(susceptibility) {
  return Object.entries(susceptibility ?? {}).filter(([, o]) => typeof o?.context === 'string')
    .map(([key, o]) => ({ key, name: floodName(key), text: o.context, sources: o.data_sources ?? [] }))
}

const fmt = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 })
const pct = new Intl.NumberFormat(undefined, { style: 'percent', maximumFractionDigits: 0 })
const FACTS = {
  river_name: ['Nearest river', (v) => v],
  river_km: ['Distance to the river', (v) => `${fmt.format(v)} km`],
  wet_share: ['Ground within 2 km seen under water at times', (v) => pct.format(v)],
  slope_deg: ['Mean slope of the area', (v) => `${fmt.format(v)}°`],
  heavy_rain_days: ['Days a year with 50 mm of rain or more', (v) => fmt.format(v)],
  built_share: ['Built-up share of the area', (v) => pct.format(v)],
  relief_m: ['Height difference within 5 km', (v) => `${fmt.format(v)} m`],
  stream_upa_km2: ['Land draining to the largest stream in the area', (v) => `${fmt.format(v)} km²`],
  coast_km: ['Distance to the coast', (v) => `${fmt.format(v)} km`],
  sea_level_m: ['Highest sea level, 2005–2024', (v) => `${fmt.format(v)} m`],
  lowest_m: ['Lowest ground in the area', (v) => `${fmt.format(v)} m`],
  snow_months: ['Snowy months a year nearby', (v) => fmt.format(v)],
  coldest_month_c: ['Coldest month’s mean temperature', (v) => `${fmt.format(v)} °C`],
  lake_km: ['Nearest glacial lake', (v) => `${fmt.format(v)} km`],
}

/** The facts behind a type's place in the list, as [label, value] pairs. */
export function factRows(facts) {
  return Object.entries(facts ?? {}).filter(([k]) => FACTS[k]).map(([k, v]) => [FACTS[k][0], FACTS[k][1](v)])
}

/** Every option, strongest evidence first. Types whose maps are the same are one option with a joined name. */
export function floodOptions(susceptibility) {
  const fit = Object.entries(susceptibility ?? {})
    .filter(([, o]) => o?.place?.fits && o.place.rank && o.status === 'available' && o.map
      && PASSED.includes(o.validation_status))
    .sort(([, a], [, b]) => a.place.rank - b.place.rank)
  const used = new Set()
  const out = []
  for (const [key, o] of fit) {
    if (used.has(key)) continue
    const keys = [key, ...(o.same_map_as ?? []).filter((k) => fit.some(([x]) => x === k) && !used.has(k))]
    keys.forEach((k) => used.add(k))
    const names = keys.map(floodName)
    out.push({
      key, keys, name: and([names[0], ...names.slice(1).map((n) => n.toLowerCase())]),
      blurb: TYPES[key]?.blurb ?? null, where: o.where ?? null, map: o.map, method: o.method ?? null,
      facts: factRows(o.place.facts), lakes: o.lakes ?? [], value: o.value,
      sources: (o.data_sources ?? []).filter((s) => !s.startsWith('none')),
    })
  }
  return out
}

/** Whether every type could be checked: false when a source of some check failed (retry), null before any result. */
export function placeChecked(susceptibility) {
  const offered = Object.values(susceptibility ?? {}).filter((o) => o?.offered && o.record)
  if (!offered.length) return null
  return offered.every((o) => o.place != null)
}

/** The headline (the chosen option, else the strongest) and up to two others, of the first three options. */
export function floodView(susceptibility, chosen) {
  const shown = floodOptions(susceptibility).slice(0, 3)
  const head = shown.find((o) => o.keys.includes(chosen)) ?? shown[0] ?? null
  return { head, main: shown[0] ?? null, also: shown.filter((o) => o !== head) }
}

export const NOTHING = 'No flood type stands out for this area.'
export const FOOTNOTE = 'Shows where water is likely to reach first. It doesn’t predict when a flood will happen.'

/** One plain paragraph for the report and screen readers. */
export function floodSummary(susceptibility) {
  const { main, also } = floodView(susceptibility)
  if (!main) return NOTHING
  let s = `Main flood risk here: ${main.name.toLowerCase()}.`
  if (main.where) s += ` ${main.where}`
  if (also.length) s += ` Also possible here: ${and(also.map((o) => o.name.toLowerCase()))}.`
  return s
}

/** The ward unit type of a result ('ward:<boundary id>'), or null. */
export function wardUnitType(result) {
  return Object.keys(result?.wards ?? {}).find((t) => t.startsWith('ward:')) ?? null
}
