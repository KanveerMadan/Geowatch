export const lands = ['water', 'trees', 'built', 'crops', 'bare', 'other', 'snow', 'wetland']
export const names = ['Water', 'Trees', 'Built-up', 'Farmland', 'Bare ground', 'Other land', 'Snow / ice', 'Wetland']
export const transitions = [
  ['#fa5a63', 'Vegetation → built-up'], ['#ba8056', 'Vegetation → bare ground'],
  ['#4daeff', 'Land → water'], ['#ffd65a', 'Water → land'],
  ['#75d99a', 'Bare or built → vegetation'], ['#ff9f49', 'Farmland ↔ other land'],
  ['#cb9af0', 'Other clear transition'],
]
export const greenKey = [['#47cb9b', 'Greener'], ['#dc8e65', 'Less green']]
export const buildingKey = [['#64f5af', 'Footprint appeared'], ['#ff6675', 'Footprint disappeared']]
export const views = { transitions: 'What changed into what', before: 'Before', after: 'After', swipe: 'Swipe',
  ndvi: 'Greenness', buildings: 'Building footprints' }
const vegetation = new Set([1, 3, 5])
export function transitionIndex(a, b) {
  if (a === b) return -1
  if (b === 0) return 2
  if (a === 0) return 3
  if (vegetation.has(a) && b === 2) return 0
  if (vegetation.has(a) && b === 4) return 1
  if ((a === 2 || a === 4) && vegetation.has(b)) return 4
  if ((a === 5 && b === 3) || (a === 3 && b === 5)) return 5
  return 6
}

export const readCells = (data) => Uint8Array.from(atob(data.cells), c => c.charCodeAt(0))
const rgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16))
const palette = [...transitions, ...greenKey, ...buildingKey].map(([hex]) => rgb(hex))
export function drawRaster(data, cells, view, selected) {
  if (!['transitions', 'ndvi', 'buildings'].includes(view)) return null
  const canvas = document.createElement('canvas')
  canvas.width = data.width
  canvas.height = data.height
  const ctx = canvas.getContext('2d')
  const img = ctx.createImageData(canvas.width, canvas.height)
  const index = lands.indexOf(selected)
  for (let i = 0; i < cells.length; i += 4) {
    const [code, certainty, nd, foot] = cells.subarray(i, i + 4)
    let color, alpha = 215
    if (view === 'transitions') {
      const a = code >> 3, b = code & 7
      if (certainty < 2 || a === b || (index >= 0 && index !== a && index !== b)) continue
      color = palette[transitionIndex(a, b)]
    } else if (view === 'ndvi') {
      if (nd === 255 || nd === 127) continue
      color = palette[nd > 127 ? 7 : 8]
      alpha = Math.min(240, 90 + Math.abs(nd - 127) * 4)
    } else {
      if (foot !== 1 && foot !== 2) continue
      const x = (i / 4) % data.width, stride = data.width * 4
      if (x && x < data.width - 1 && [i-4, i+4, i-stride, i+stride].every(j => cells[j+3] === foot)) continue
      color = palette[foot === 1 ? 9 : 10]
    }
    img.data.set([...color, alpha], i)
  }
  ctx.putImageData(img, 0, 0)
  return canvas.toDataURL()
}

export function csv(data) {
  const head = ['Category', 'Unit', 'From year', 'To year', 'Then', 'Then ±', 'Now', 'Now ±',
    'Change', 'Relative change (%)', 'Change ±', 'Finding', 'Confidence', 'Reason']
  const rows = data.rows.map(r => [r.label, r.unit, ...(['buildings', 'foot'].includes(r.key) ? data.building_years : data.years),
    r.values[0], r.widths[0], r.values[1], r.widths[1], r.clear ? r.delta : '', r.clear ? r.percent : '',
    r.spread, r.delta == null ? r.reason : r.clear ? 'Clear change' : 'No clear change', r.confidence, r.reason])
  return [head, ...rows].map(row => row.map(v => '"' + String(v ?? '').replaceAll('"', '""') + '"').join(',')).join('\r\n')
}
