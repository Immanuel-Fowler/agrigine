'use client';
// What is predicted for every county, model by model, from predict/index.json (the registry's cards and serving table).
import { usePredict, type ModelCard, type ModelTarget } from '@/lib/predict';

const pctOf = (v: number | null) => (v == null ? '—' : `${v >= 0 ? '+' : '−'}${Math.round(Math.abs(v) * 100)}%`);
const FAMILY_ORDER = ['Alpha', 'Beta', 'Gamma', 'Delta', 'Epsilon', 'Zeta', 'Eta', 'Theta'];
const familyRank = (m: ModelCard) => FAMILY_ORDER.findIndex(g => m.family.startsWith(g));

/** One line per target at the nearest horizon: the skill and whether the model or the baseline serves. */
function Targets({ targets }: { targets: ModelTarget[] }) {
  const h = targets.some(x => x.h === '1') ? '1' : targets[0]?.h;
  const rows = targets.filter(x => x.h === h);
  const served = rows.filter(x => x.serves === 'model').length;
  return (
    <>
      <div><dt>Serves</dt><dd>{served === rows.length ? 'The model, everywhere it was tested' : served === 0 ? 'The baseline (the model did not beat it by 5%)' : `The model for ${served} of ${rows.length} targets; the baseline elsewhere`}</dd></div>
      <div><dt>Tested on 2016–2025{h !== '1' ? '' : ', one season ahead'}</dt>
        <dd>
          <ul className="predict-targets">
            {rows.map(x => <li key={x.t}><b>{x.t.replace(':', ' · ').replace(/_/g, ' ')}</b> {pctOf(x.skill)}{x.coverage != null ? `, coverage ${x.coverage.toFixed(2)}` : ''}{x.serves === 'baseline' ? ' (baseline shown)' : ''}</li>)}
          </ul>
        </dd></div>
    </>
  );
}

export default function ModelCards() {
  const { index, missing } = usePredict();
  if (missing) return <p className="acct-note">This build has no published predictions yet; see the repo&apos;s BENCHMARKS.md for the model scores.</p>;
  if (!index) return <p className="acct-note">Loading the model cards…</p>;
  const models = [...index.models].sort((a, b) => familyRank(a) - familyRank(b) || a.code.localeCompare(b.code));
  return (
    <>
      <p className="predict-lede">Built {index.builtAt.slice(0, 10)} from records through {index.observedThrough}; every score is on seasons the model never saw. <em>Skill</em> is how much closer the model came than its baseline; a model serves the app only where it won by 5% or more.</p>
      <section className="predict-grid" aria-label="Predictions">
        {models.map(m => (
          <article key={m.code} className="predict-card">
            <span className="predict-tag live">{m.family}</span>
            <h2>{m.name}</h2>
            <p className="predict-q">{m.target}</p>
            <dl>
              <div><dt>How</dt><dd>{m.algorithm}</dd></div>
              <div><dt>Against</dt><dd>{m.baseline}</dd></div>
              <Targets targets={m.targets} />
              {m.deviations?.length ? <div><dt>Departs from the plan</dt><dd><ul className="predict-targets">{m.deviations.map(d => <li key={d}>{d}</li>)}</ul></dd></div> : null}
              <div><dt>Card</dt><dd>{m.code} · {m.id}</dd></div>
            </dl>
          </article>
        ))}
      </section>
    </>
  );
}
