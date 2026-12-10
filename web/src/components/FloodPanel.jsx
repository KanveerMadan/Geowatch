import { contextNotes, floodRows, floodSummary } from '../lib/flood.js'
import { groupState, outputsOf } from '../lib/stages.js'
import TrustBadge from './TrustBadge.jsx'
import { Skeleton } from './bits.jsx'
import { Reveal } from './PanelBits.jsx'

const rgba = ([r, g, b, a]) => `rgba(${r}, ${g}, ${b}, ${a / 255})`

/** Each flood type: what its signed record says and, where it passed, the
 *  area's ranking or scenario. No record, no result. */
export default function FloodPanel({ job, type, onType }) {
  if (!job) return null
  const outputs = outputsOf(job)
  const state = groupState(job, 'susceptibility')
  const rows = floodRows(outputs.susceptibility)
  const notes = contextNotes(outputs.susceptibility)
  const shown = rows.find((r) => r.key === type && r.mapped)
  return (
    <section aria-busy={state === 'waiting'}>
      <h3 className="section-title">Floods</h3>
      {state === 'waiting' && (
        <div className="skeleton-rows">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} h={52} />)}</div>
      )}
      {state === 'failed' && !outputs.susceptibility && (
        <p className="muted">The flood types could not be read in this run. Retry to try again.</p>
      )}
      {outputs.susceptibility && (
        <Reveal k="flood">
          <p className="lead summary">{floodSummary(outputs.susceptibility)}</p>
          {shown && (
            <p className="caption fllegend">
              {shown.name}:
              {shown.map.legend.map((l) => (
                <span key={l.label}><i style={{ background: rgba(l.rgba) }} aria-hidden="true" /> {l.label}</span>
              ))}
            </p>
          )}
          <ul className="flrows">
            {rows.map((r) => {
              const body = (
                <>
                  <span className="flrow-name">{r.name}</span>
                  <span className="flrow-blurb">{r.blurb}</span>
                  <span className="flrow-scope-note muted">{r.available ? r.text : r.reason}</span>
                </>
              )
              return (
                <li key={r.key} className={`flrow${r.available ? '' : ' frow-absent'}${shown?.key === r.key ? ' frow-on' : ''}`}>
                  {r.mapped
                    ? <button type="button" className="flrow-main" aria-pressed={shown?.key === r.key}
                      onClick={() => onType(shown?.key === r.key ? 'none' : r.key)}>{body}</button>
                    : <div className="flrow-main">{body}</div>}
                  <TrustBadge of={r.trust.key} compact />
                  {shown?.key === r.key && (
                    <div className="caption fldetail">
                      <p>{r.method}</p>
                      {r.lakes.length > 0 && (
                        <p>{r.lakes.slice(0, 6).map((k) => `${k.name} (${(k.volume_m3 / 1e6).toFixed(2)} million m³, ${k.volume_rule})`).join('; ')}</p>
                      )}
                    </div>
                  )}
                  {r.record && (
                    <p className="caption fldetail">
                      {r.scale && <strong className="flrow-scale">{r.scale} </strong>}
                      {r.strength} {r.recordText} {r.also ? `${r.also}. ` : ''}
                      <a href={r.record.url} target="_blank" rel="noreferrer">{r.link}</a>
                      {r.record.record_30m && (
                        <>
                          {' · '}
                          <a href={r.record.record_30m.url} target="_blank" rel="noreferrer">30 m test record ({r.record.record_30m.outcome})</a>
                        </>
                      )}
                    </p>
                  )}
                </li>
              )
            })}
          </ul>
          {notes.length > 0 && (
            <ul className="flnotes caption" aria-label="Untested context">
              {notes.map((n) => <li key={n.key}><strong>{n.name}:</strong> {n.text}</li>)}
            </ul>
          )}
          <p className="caption">An unavailable type, or ground outside the top 25 %, does not mean the place is safe.</p>
        </Reveal>
      )}
    </section>
  )
}
