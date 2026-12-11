import { FOOTNOTE, NOTHING, contextNotes, floodView, placeChecked } from '../lib/flood.js'
import { groupState, outputsOf } from '../lib/stages.js'
import { Skeleton } from './bits.jsx'
import { Disclosure, Reveal } from './PanelBits.jsx'

const rgba = ([r, g, b, a]) => `rgba(${r}, ${g}, ${b}, ${a / 255})`

/** The figures behind the headline, one click deeper. */
function Figures({ o }) {
  return (
    <Disclosure label="Figures and sources">
      <dl className="kv">
        {o.facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
        {o.method && <div><dt>Method</dt><dd>{o.method}</dd></div>}
        {o.lakes.length > 0 && (
          <div><dt>Lakes</dt><dd>{o.lakes.slice(0, 6).map((k) => `${k.name} (${(k.volume_m3 / 1e6).toFixed(2)} million m³, ${k.volume_rule})`).join('; ')}</dd></div>
        )}
        {o.value?.cell_m && <div><dt>Map cells</dt><dd>{o.value.cell_m} m</dd></div>}
        <div><dt>Sources</dt><dd>{o.sources.map((s) => <span key={s} className="kv-src">{s}</span>)}</dd></div>
      </dl>
    </Disclosure>
  )
}

/** The flood type that fits this place best, where it floods first, and up to two others that also fit. */
export default function FloodPanel({ job, type, onType }) {
  if (!job) return null
  const outputs = outputsOf(job)
  const state = groupState(job, 'susceptibility')
  const s = outputs.susceptibility
  const { head, main, also } = floodView(s, type)
  const notes = contextNotes(s)
  const checked = placeChecked(s)
  return (
    <section aria-busy={state === 'waiting'}>
      <h3 className="section-title">Floods</h3>
      {state === 'waiting' && (
        <div className="skeleton-rows">{[0, 1, 2].map((i) => <Skeleton key={i} h={52} />)}</div>
      )}
      {state === 'failed' && !s && (
        <p className="muted">The flood check could not run in this run. Retry to try again.</p>
      )}
      {s && (
        <Reveal k="flood">
          {head ? (
            <>
              <p className="flhead">
                <span className="flhead-kicker">{head === main ? 'Main flood risk here' : 'Also possible here'}</span>
                <span className="flhead-name">{head.name}</span>
              </p>
              {head.where && <p className="lead summary">{head.where}</p>}
              <p className="caption fllegend">
                {head.map.legend.map((l) => (
                  <span key={l.label}><i style={{ background: rgba(l.rgba) }} aria-hidden="true" /> {l.label}</span>
                ))}
              </p>
              {head.blurb && <p className="caption">{head.blurb}</p>}
              {also.length > 0 && (
                <div className="flalso">
                  <span className="caption">{head === main ? 'Also possible here:' : 'Other options:'}</span>
                  {also.map((o) => (
                    <button key={o.key} type="button" className="flalso-btn" onClick={() => onType(o.key)}>
                      {o.name}{o === main ? ' (main risk)' : ''}
                    </button>
                  ))}
                </div>
              )}
              <Figures o={head} />
            </>
          ) : state !== 'waiting' && (
            <p className="lead summary">{checked === false ? 'The place could not be checked in this run. Retry to try again.' : NOTHING}</p>
          )}
          {notes.length > 0 && (
            <ul className="flnotes caption" aria-label="Other warnings">
              {notes.map((n) => <li key={n.key}><strong>{n.name}:</strong> {n.text}</li>)}
            </ul>
          )}
          <p className="caption">{FOOTNOTE}</p>
        </Reveal>
      )}
    </section>
  )
}
