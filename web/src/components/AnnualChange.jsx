import { useEffect, useMemo, useState } from 'react'
import { createPortal } from 'react-dom'
import { Buildings, Drop, Tree, House, Grains, Mountains, Leaf, Plant, Snowflake, Waves, DownloadSimple } from '@phosphor-icons/react'
import { getAnnualChange } from '../lib/api.js'
import { buildingKey, csv, drawRaster, greenKey, names, readCells, transitions, views } from '../lib/annualChange.js'
import { dynamicWorldCredit } from '../lib/changeHistory.js'
import { toUnit } from '../lib/overlay.js'
import { TimeScrubber } from './ChangeDock.jsx'
import SwipeOverlay from './SwipeOverlay.jsx'
import '../styles/annual.css'

const icons = { water: [Drop, '#66b9f9'], trees: [Tree, '#76ce94'], built: [House, '#ff9492'], crops: [Grains, '#edc76e'],
  bare: [Mountains, '#c59778'], other: [Plant, '#a6bd83'], snow: [Snowflake, '#aacede'], wetland: [Waves, '#75c4c4'],
  ndvi: [Leaf, '#75d5ab'], buildings: [Buildings, '#a9b5d6'], foot: [Buildings, '#a9b5d6'] }
const cache = new Map()
export const defaultPair = year => [year - 5, year]
function useAnnual(id, pair) {
  const key = [id, ...pair].join('/')
  const [state, setState] = useState(null)
  const [attempt, retry] = useState(0)
  useEffect(() => {
    if (!id || cache.has(key)) return
    const ctl = new AbortController()
    const timer = setTimeout(async () => {
      try {
        const data = await getAnnualChange(id, pair, ctl.signal)
        if (ctl.signal.aborted) return
        cache.set(key, data)
        if (cache.size > 6) cache.delete(cache.keys().next().value)
        setState({ key })
      } catch (e) {
        if (!ctl.signal.aborted) setState({ key, error: e.status === 429
          ? e.detail || 'The comparison service is busy.' : 'The annual comparison could not be loaded.' })
      }
    }, 350)
    return () => { clearTimeout(timer); ctl.abort() }
  }, [id, key, attempt]) // the key includes both years
  return { data: cache.get(key), error: state?.key === key && state.error,
    retry: () => { setState(null); retry(n => n + 1) } }
}
function digits(v, unit) {
  if (v == null) return '—'
  const resolution = unit === 'buildings' ? 1 : .001
  if (v !== 0 && Math.abs(v) < resolution) return (v < 0 ? '−' : '') + '<' + resolution
  return v.toLocaleString(undefined, { maximumFractionDigits: unit === 'buildings' ? 0 : 3,
    minimumFractionDigits: unit === 'NDVI' ? 2 : 0 })
}
const signed = n => n > 0 ? '+' : ''
const isBuilding = key => key === 'foot' || key === 'buildings'
const month = new Intl.DateTimeFormat('en', { month: 'short', year: 'numeric', timeZone: 'UTC' })
function periodLabel([a, b]) {
  return a.endsWith('01-01') && b.endsWith('01-01') ? a.slice(0, 4) :
    month.format(new Date(a)) + ' – ' + month.format(new Date(Date.parse(b) - 86400000))
}

function Table({ data, selected, onSelect }) {
  return <div className="annual-scroll" tabIndex={0} aria-label="Annual comparison table">
    <table className="annual-table"><thead><tr>{['Category', 'Then', 'Now', 'Change', '± range', 'Confidence'].map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
      <tbody>{data.rows.map(r => {
        const [Icon, hue] = icons[r.key]
        const label = <><Icon size={16} weight="fill" style={{ color: hue }} /><span>{r.label}<small>{r.unit}{isBuilding(r.key) && ' · ' + data.building_years.join('–')}</small></span></>
        return <tr key={r.key} data-selected={selected === r.key} data-clear={r.clear}>
          <th scope="row">{onSelect ? <button type="button" aria-pressed={selected === r.key} onClick={() => onSelect(r.key)}>{label}</button> : <span className="annual-label">{label}</span>}</th>
          {r.values.map((v, i) => <td key={i}>{digits(v, r.unit)}<small>{v != null && '±' + digits(r.widths[i], r.unit)}</small>
            {r.shares && v != null && <small>{digits(Math.round(r.shares[i] * 10) / 10)}%</small>}</td>)}
          <td>{r.delta == null ? (isBuilding(r.key) && r.values.some(v => v == null) ? 'Not available for this area' : 'Unavailable')
            : r.clear ? <>{signed(r.delta)}{digits(r.delta, r.unit)}<small>{r.percent != null ? signed(r.percent) + digits(Math.round(r.percent * 10) / 10) + '%' : 'Newly observed'}</small></> : 'No clear change'}</td>
          <td>{r.spread == null ? '—' : '±' + digits(r.spread, r.unit)}</td>
          <td><details><summary>{r.confidence}</summary><span>{r.reason}</span></details></td>
        </tr>
      })}</tbody></table></div>
}
function Legend({ view, years }) {
  const key = view === 'transitions' ? transitions : view === 'ndvi' ? greenKey : view === 'buildings' ? buildingKey : []
  return key.length ? <div className="annual-key" aria-label="Map legend">{key.map(([h, name]) =>
    <span key={name}><i style={{ background: h }} />{name}</span>)}<span><i />No clear change or no data</span></div> :
    <p className="caption">{view === 'swipe' ? 'Drag the divider between the two annual pictures.' :
      'Annual satellite picture · ' + years[view === 'before' ? 0 : 1]}</p>
}
function Top({ data }) {
  return <section><h4>Largest land-cover transitions</h4>{data.top.length ?
    <ol className="annual-top">{data.top.map(t => <li key={t.before + t.after}><span>{t.before} → {t.after}</span><b>{digits(t.area)} km²</b></li>)}</ol> :
    <p className="caption">No clear transitions in the observed area.</p>}</section>
}
function Credit({ data }) {
  return <p className="caption annual-credit">{dynamicWorldCredit} <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. Building estimates from Google Open Buildings 2.5D Temporal (CC BY 4.0).
    Land shares use the {digits(data.measured_km2)} km² observed in both years.</p>
}
function Download({ data }) {
  return <a className="annual-download" href={'data:text/csv;charset=utf-8,' + encodeURIComponent(csv(data))}
    download={'geowatch-change-' + data.years.join('-') + '.csv'}><DownloadSimple size={16} />Download summary CSV</a>
}
function Status({ error, retry }) {
  return <p className="annual-status" role="status">{error ? <>{error} <button type="button" onClick={retry}>Retry</button></> : 'Comparing annual satellite observations…'}</p>
}
function MapLayer({ map, bbox, data, cells, view, raster }) {
  const [split, setSplit] = useState(.5)
  const [tip, setTip] = useState(null)
  useEffect(() => {
    if (!map || !bbox || !cells || !['transitions', 'ndvi', 'buildings'].includes(view)) return
    const unit = toUnit(bbox)
    const inspect = e => {
      const [x, y] = unit([e.lngLat.lng, e.lngLat.lat])
      if (x < 0 || y < 0 || x >= 1 || y >= 1) return setTip(null)
      const i = 4 * (Math.floor(y * data.height) * data.width + Math.floor(x * data.width))
      const code = cells[i], level = cells[i + 1]
      let message = !level ? 'No shared land-cover observations' : names[code >> 3] + ' (' + data.years[0] + ') → ' + names[code & 7] + ' (' + data.years[1] + ')'
      let why = level ? ['','Low','Medium','High'][level] + ' confidence' : ''
      if (view === 'ndvi') {
        const n = cells[i + 2]
        message = n === 255 ? 'No shared greenness observations' : n === 127 ? 'No clear change in greenness' : (n > 127 ? 'Greener' : 'Less green')
        why = data.years.join(' → ')
      }
      if (view === 'buildings') {
        message = ({0:'No clear footprint change',1:'Footprint appeared',2:'Footprint disappeared'})[cells[i+3]] || 'Not available for this area'
        why = data.building_years.join(' → ')
      }
      setTip({ message, why, x: Math.min(window.innerWidth - 240, Math.max(8, e.point.x + 12)), y: Math.max(12, e.point.y - 66) })
    }
    const clear = () => setTip(null)
    const listeners = { mousemove: inspect, click: inspect, mouseout: clear, movestart: clear }
    for (const [event, handler] of Object.entries(listeners)) map.on(event, handler)
    return () => {
      for (const [event, handler] of Object.entries(listeners)) map.off(event, handler)
      clear()
    }
  }, [map, bbox, cells, data, view])
  if (!map || !bbox) return null
  const photo = i => ({ year: data.years[i], url: data.pictures[i], state: data.pictures[i] ? 'ready' : 'missing' })
  const before = raster ? { url: raster } : photo(view === 'after' ? 1 : 0)
  return <><SwipeOverlay map={map} bbox={bbox} before={before} after={photo(1)} single={view !== 'swipe'} split={split} onSplit={setSplit} />
    {tip && <div className="annual-tip" role="status" style={{ left: tip.x, top: tip.y }}>{tip.message}<small>{tip.why}</small></div>}</>
}

export default function AnnualChange({ id, bbox, map, host, place, report, onClear, pair, endYear, onPair, advanced, onAdvanced, children }) {
  const { data, error, retry } = useAnnual(id, pair)
  const [view, setView] = useState('transitions')
  const [selected, setSelected] = useState(null)
  const cells = useMemo(() => data && readCells(data), [data])
  const raster = useMemo(() => data && !advanced && drawRaster(data, cells, view, selected), [data, cells, view, selected, advanced])
  const choose = key => {
    setView(isBuilding(key) ? 'buildings' : key === 'ndvi' ? 'ndvi' : 'transitions')
    setSelected(selected === key ? null : key)
    onAdvanced(false)
  }
  return <>{data && !advanced && <MapLayer map={map} bbox={bbox} cells={cells} view={view} data={data} raster={raster} />}
    {data && !advanced && <aside className="legend annual-map-key" aria-label="Active map view">
      <strong>{views[view]}</strong><Legend view={view} years={pair} />
      {view === 'transitions' && data.top.length > 0 && <details><summary>Largest transitions</summary><Top data={data} /></details>}
    </aside>}
    {host && createPortal(<section className="annual">
      <header><div className="annual-place"><h2>{place || 'Selected area'}</h2><div>
        <a href={report} target="_blank" rel="noopener">Area report</a><button type="button" onClick={onClear}>Clear area</button></div></div>
        <h3 aria-label="Comparison years"><span>{pair.join(' → ')}</span></h3>{data && <p className="annual-headline">{data.headline}</p>}</header>
      <div className="annual-years"><p>Pick any two years</p>
        <TimeScrubber years={Array.from({ length: endYear - 2015 }, (_, i) => i + 2016)} pair={pair} status={{}} onPair={onPair} />
        {data && <p className="caption">{data.periods.map(periodLabel).join(' vs ')}{pair[1] > 2023 && ' · Buildings latest available: 2023'}</p>}</div>
      {data ? <>
        <Table data={data} selected={selected} onSelect={choose} />
        <div><h4>Map view</h4><div className="annual-views">{Object.entries(views).map(([k,label]) => <button type="button" key={k}
          aria-pressed={view === k && !advanced} onClick={() => { setView(k); setSelected(null); onAdvanced(false) }}>{label}</button>)}</div></div>
        <Legend view={view} years={pair} />
        {view === 'buildings' && <p className="caption">{data.rows.find(r => r.key === 'foot').reason} Outlines follow changed 10 m cells.</p>}
        <Top data={data} /><Download data={data} /><Credit data={data} />
        <p className="caption">Report links last until the free server clears its stored results.</p>
      </> : <Status error={error} retry={retry} />}
      <details className="annual-advanced" open={advanced} onToggle={e => onAdvanced(e.currentTarget.open)}>
        <summary>Advanced details</summary>{advanced && children}</details>
    </section>, host)}</>
}

export function AnnualReport({ id, pair }) {
  const { data, error, retry } = useAnnual(id, pair)
  const raster = useMemo(() => data && drawRaster(data, readCells(data), 'transitions', null), [data])
  if (!data) return <Status error={error} retry={retry} />
  return <section className="annual annual-report"><h3>{data.periods.map(periodLabel).join(' → ')}</h3>
    <p className="annual-headline">{data.headline}</p><Table data={data} />
    <figure><div className="annual-printmap" style={{ aspectRatio: data.width + '/' + data.height }}>
      {data.pictures[1] && <img src={data.pictures[1]} alt="" />}<img src={raster} alt="Clear land-cover transitions inside the analysed area" /></div>
      <figcaption>Land-cover transitions on the later annual satellite image. North is up.</figcaption></figure>
    <Legend view="transitions" years={pair} /><Top data={data} /><Download data={data} /><Credit data={data} /></section>
}
