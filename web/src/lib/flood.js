/*
 * The Flood tab, read from the result contract's `susceptibility` group:
 * one row per flood type, in the contract's order. Only a type whose signed
 * record passed (analysis/flood_records.py) may carry a result; everything
 * else is unavailable, with its reason and never a number.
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
  embankment_dam_breach: { name: 'Dam failure' },
  snowmelt_ice_jam: { name: 'Snowmelt', blurb: 'Rivers rising from melting snow.' },
  tsunami: { name: 'Tsunami' },
}

export function floodName(key) {
  return TYPES[key]?.name ?? String(key).replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())
}

/** Untested context notes (dam failure, tsunami) that fired for the area: never scores. */
export function contextNotes(susceptibility) {
  return Object.entries(susceptibility ?? {}).filter(([, o]) => typeof o?.context === 'string')
    .map(([key, o]) => ({ key, name: floodName(key), text: o.context, sources: o.data_sources ?? [] }))
}

/** What the area's own result says, in one line. */
function resultText(v) {
  if (v?.kind === 'ranking') return `Ranks the area's own cells (${v.cells} of ${v.cell_m} m): the top 10 % and 25 % rank as the most flood-prone within it.`
  if (v?.kind === 'scenario') return `If ${v.lakes === 1 ? 'this lake' : `one of these ${v.lakes} lakes`} failed, water would run through the marked part of the area.`
  return null
}

/** One row per offered flood type in the result, in the result's order. */
export function floodRows(susceptibility) {
  return Object.entries(susceptibility ?? {}).filter(([, o]) => o?.offered !== false).map(([key, o]) => {
    const trust = trustOf(o)
    const r = readOutput(o)
    const v = o?.value
    const available = PASSED.includes(trust.key) && o?.status === 'available' && ['ranking', 'scenario'].includes(v?.kind)
      && !!o.record
    return {
      key, name: floodName(key), blurb: TYPES[key]?.blurb ?? null, trust, available,
      value: available ? v : null, map: available ? o.map ?? null : null, mapped: available && !!o.map,
      text: available ? resultText(v) : null, method: available ? o.method ?? null : null,
      lakes: available ? o.lakes ?? [] : [],
      reason: available ? null : r.reason ?? o?.reason ?? 'no record',
      sources: (o?.data_sources ?? []).filter((s) => !s.startsWith('none')),
    }
  })
}

/** One plain paragraph for the top of the tab and the report. */
export function floodSummary(susceptibility) {
  const rows = floodRows(susceptibility)
  const ok = rows.filter((r) => r.available)
  if (!ok.length) return 'No flood type is available here.'
  const names = ok.map((r) => r.name.toLowerCase())
  return `Available here: ${names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`}. The other types are unavailable. A ranking compares places inside this area only. It is not a forecast, a depth or a chance of flooding.`
}

/** The ward unit type of a result ('ward:<boundary id>'), or null. */
export function wardUnitType(result) {
  return Object.keys(result?.wards ?? {}).find((t) => t.startsWith('ward:')) ?? null
}
