import { floodRows, floodSummary } from '../lib/flood.js'
import { groupState, outputsOf } from '../lib/stages.js'
import TrustBadge from './TrustBadge.jsx'
import { Skeleton } from './bits.jsx'
import { Reveal } from './PanelBits.jsx'

/** Each flood type and what its signed record says. No record, no score. */
export default function FloodPanel({ job }) {
  if (!job) return null
  const outputs = outputsOf(job)
  const state = groupState(job, 'susceptibility')
  const rows = floodRows(outputs.susceptibility)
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
          <ul className="flrows">
            {rows.map((r) => (
              <li key={r.key} className={`flrow${r.available ? '' : ' frow-absent'}`}>
                <div className="flrow-main">
                  <span className="flrow-name">{r.name}</span>
                  <span className="flrow-blurb">{r.blurb}</span>
                  <span className="flrow-scope-note muted">{r.reason}</span>
                </div>
                <TrustBadge of={r.trust.key} compact />
              </li>
            ))}
          </ul>
          <p className="caption">An unavailable type does not mean the area is safe from it.</p>
        </Reveal>
      )}
    </section>
  )
}
