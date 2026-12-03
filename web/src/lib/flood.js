/*
 * The Flood tab, read from the result contract's `susceptibility` group:
 * one row per flood type, in the contract's order. Each type shows what its
 * signed record says (analysis/flood_records.py). Only `validated` and
 * `validated_baseline` may carry a result; everything else is unavailable,
 * with its reason and never a number.
 */
import { readOutput, trustOf } from './contract.js'

const PASSED = ['validated', 'validated_baseline']

const TYPES = {
  pluvial: { name: 'Surface water', blurb: 'Heavy rain collecting where it falls, because it cannot drain or soak in.' },
  fluvial: { name: 'River', blurb: 'Rivers and streams overflowing onto the low ground beside them.' },
  coastal: { name: 'Coastal', blurb: 'Sea water reaching low land near the shore.' },
  flash_flood: { name: 'Flash flood', blurb: 'Fast runoff from steep ground after intense rain.' },
  waterlogging: { name: 'Waterlogging', blurb: 'Flat, low ground where water stands for days after rain.' },
  debris_flow_glof: { name: 'Glacial lake outburst', blurb: 'Water released when a glacial lake fails.' },
  embankment_dam_breach: { name: 'Dam or embankment breach', blurb: 'Water released when a dam or embankment fails.' },
  snowmelt_ice_jam: { name: 'Snowmelt and ice jam', blurb: 'Rivers rising from melting snow or blocked by ice.' },
  compound: { name: 'Compound', blurb: 'Two or more kinds of flooding together.' },
  groundwater: { name: 'Groundwater' },
  tsunami: { name: 'Tsunami' },
}

export function floodName(key) {
  return TYPES[key]?.name ?? String(key).replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())
}

/** One row per offered flood type in the result, in the result's order. */
export function floodRows(susceptibility) {
  return Object.entries(susceptibility ?? {}).filter(([, o]) => o?.offered !== false).map(([key, o]) => {
    const trust = trustOf(o)
    const passed = PASSED.includes(trust.key)
    const r = readOutput(o)
    return {
      key, name: floodName(key), blurb: TYPES[key]?.blurb ?? null, trust,
      available: passed && r.measured, value: passed && r.measured ? r.value : null,
      reason: r.reason ?? o?.reason ?? 'no record', mapped: false,
      sources: (o?.data_sources ?? []).filter((s) => !s.startsWith('none')),
    }
  })
}

/** One plain paragraph for the top of the tab and the report. */
export function floodSummary(susceptibility) {
  const rows = floodRows(susceptibility)
  const ok = rows.filter((r) => r.available)
  if (!ok.length) return 'No flood type is available here. Each one stays unavailable until its test is finished and passed.'
  const names = ok.map((r) => r.name.toLowerCase())
  return `Available here: ${names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`}. The other types are unavailable.`
}

/** The ward unit type of a result ('ward:<boundary id>'), or null. */
export function wardUnitType(result) {
  return Object.keys(result?.wards ?? {}).find((t) => t.startsWith('ward:')) ?? null
}
