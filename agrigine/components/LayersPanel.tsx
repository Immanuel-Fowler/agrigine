'use client';
import Link from 'next/link';
import { CROPS, CROP_NAME, CROP_TITLE, STATES, STATE_CODES } from '@/lib/constants';
import type { MapStyle } from '@/lib/compute';
import { CROP_KEY, CROP_LABEL } from '@/lib/farmcsv';
import { savedModelValue } from '@/lib/farmmodel';
import { modelName } from '@/lib/farms';
import { num } from '@/lib/format';
import { CATEGORIES, CATEGORY_IDS, METRIC_IDS, metric, scopeOf, type MetricId } from '@/lib/metrics';
import { formatDay, isPredictedDay, isPredictedYear, seasonYearOf } from '@/lib/daily';
import { REGIONS, type ConditionId, type RefLayer, type Rule } from '@/lib/state';
import { valueSpread } from '@/lib/compute';
import { useMemo, useState } from 'react';
import { useExplorer } from './explorer-context';
import { CategoryIcon, ChevronLeftIcon, LayersIcon } from './icons';

const CONDITIONS: { id: ConditionId; label: string }[] = [
  { id: 'drought', label: 'Severe drought this season (4+ weeks in D2+)' },
  { id: 'storms', label: 'Hit by damaging storms this season' },
  { id: 'longRecord', label: 'Long yield record (15+ reported seasons)' },
];

const REFS: { id: RefLayer; label: string }[] = [
  { id: 'imagery', label: 'Satellite imagery' },
  { id: 'dayphoto', label: 'Satellite photo of this date (clouds and all)' },
  { id: 'cities', label: 'City and town names' },
  { id: 'borders', label: 'Country borders and coastlines' },
  { id: 'states', label: 'State borders' },
  { id: 'counties', label: 'County lines' },
  { id: 'labels', label: 'Labels' },
];

function Categories() {
  const { s, dispatch } = useExplorer();
  const active = metric(s.metric).cat;
  return (
    <div>
      {CATEGORY_IDS.map(cat => {
        const open = s.openCategory === cat;
        return (
          <div key={cat} className={`cat${open ? ' open' : ''}`} style={{ ['--cc' as string]: CATEGORIES[cat].color }}>
            <button className="cat-head" aria-expanded={open} onClick={() => dispatch({ type: 'category', id: cat })}>
              <span className="cat-ic"><CategoryIcon id={cat} /></span>
              <span>{CATEGORIES[cat].name}</span>
              {active === cat && <span className="cat-on">On map</span>}
              <span className="chev" />
            </button>
            {open && (
              <div className="cat-items">
                {METRIC_IDS.filter(id => metric(id).cat === cat).map((id, n, ids) => (
                  <div key={id}>
                  {(n === 0 || scopeOf(metric(ids[n - 1])) !== scopeOf(metric(id))) && <p className="mscope">{scopeOf(metric(id))}</p>}
                  <button className="mrow" aria-pressed={s.metric === id} onClick={() => dispatch({ type: 'metric', id })}>
                    <span className="radio" />
                    <span className="mname">{metric(id).name}{metric(id).predicted && <span className="mpred">Predicted</span>}</span>
                    <span className="mramp">{metric(id).bins(s.crop).map((b, j) => <i key={j} style={{ background: b.color }} />)}</span>
                  </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

/** The signed-in farmer's farms and saved models: show them on the map, filter to their counties, jump to one. */
function MyFarmsSection() {
  const { s, bundle, byFips, myFarms, dispatch, selectCounty } = useExplorer();
  return (
    <div className="lp-sec">
      <h3>My farms</h3>
      {!myFarms ? (
        <p className="hint"><Link href="/account?next=/">Sign in</Link> to see your farms and their saved models here.</p>
      ) : !myFarms.farms.length ? (
        <p className="hint">No farms yet. <Link href="/predict">Add one on Predict</Link> and build a model from your own yields.</p>
      ) : (
        <>
          <label className="check"><input type="checkbox" checked={s.refs.farms} onChange={e => dispatch({ type: 'ref', layer: 'farms', on: e.target.checked })} /> Show my farms on the map</label>
          <label className="check"><input type="checkbox" checked={s.conditions.includes('myFarms')} onChange={() => dispatch({ type: 'condition', id: 'myFarms' })} /> Only counties with my farms</label>
          <ul className="lp-farms">
            {myFarms.farms.map(f => {
              const c = byFips.get(f.fips), models = myFarms.models.filter(m => m.farm_id === f.id);
              return (
                <li key={f.id}>
                  <button type="button" className="lp-farm" onClick={() => selectCounty(f.fips)} title="Show this farm's county">
                    <b>{f.name}</b><span>{c ? `${c.n} County, ${c.s}` : f.fips}</span>
                  </button>
                  {models.length ? (
                    <ul>
                      {models.map(m => {
                        const k = CROP_KEY[m.crop], season = seasonYearOf(s.day, k), on = s.shownModels.includes(m.id);
                        const v = c ? savedModelValue(m, c, k, bundle.years, season) : null;
                        return (
                          <li key={m.id}>
                            <label className="check lp-ftoggle">
                              <input type="checkbox" checked={on} onChange={e => dispatch({ type: 'farmModel', id: m.id, on: e.target.checked })} />
                              <span className="lp-fm">{CROP_LABEL[m.crop]} · {modelName(m.kind)}</span>
                            </label>
                            {on && <span className="lp-fnow">{season}: {v ? `${num(v.value)} bu/ac ${v.predicted ? '(predicted)' : '(model estimate)'}` : 'no estimate for this season'}</span>}
                            <span className="lp-fp">{m.predictions.map(p => `${p.year}: ${num(p.value)}`).join(' · ')} bu/ac</span>
                            <span className="lp-fs">{m.scores.skill > 0 ? `${Math.round(m.scores.skill * 100)}% better than your average` : 'Not better than your average'}</span>
                          </li>
                        );
                      })}
                    </ul>
                  ) : <p className="hint">No saved models. <Link href="/predict">Build one on Predict</Link>.</p>}
                </li>
              );
            })}
          </ul>
        </>
      )}
    </div>
  );
}

/** The key doubles as a filter: each band shows its county count, and clicking a band hides or shows those counties. */
function Key({ style }: { style: MapStyle }) {
  const { s, dispatch } = useExplorer();
  const m = metric(s.metric);
  const max = Math.max(1, ...style.counts, style.noData);
  const when = m.kind === 'daily' ? formatDay(s.day) : m.fixed ? 'does not change by season' : `${s.year} ${CROP_NAME[s.crop]} season${m.kind === 'satellite' ? ' (county-wide, all vegetation)' : ''}`;
  // From 2026 on, every value is a prediction made from data through Dec 31, 2025
  const future = !m.fixed && (m.kind === 'daily' ? isPredictedDay(s.day) : isPredictedYear(s.year));
  const row = (key: number | 'nodata', color: string | null, label: string, n: number) => {
    const on = !s.hidden.includes(key);
    return (
      <button key={String(key)} className="krow" aria-pressed={on} title={`${on ? 'Hide' : 'Show'} these counties`} onClick={() => dispatch({ type: 'toggleBin', bin: key })}>
        <span className={`ksw${color ? '' : ' hollow'}`} style={color ? { background: color } : undefined} />
        <span className="kl">{label}</span>
        <span className="kn">{n}</span>
        <span className="kbar"><i style={{ width: `${(n / max) * 100}%`, background: color ?? 'var(--line-2)' }} /></span>
      </button>
    );
  };
  return (
    <div className="key">
      <div className="key-head" style={{ ['--cc' as string]: CATEGORIES[m.cat].color }}>
        <span className="cat-ic"><CategoryIcon id={m.cat} /></span>
        <b>{m.name}</b>
        {(future || m.predicted) && <span className="pred-chip">Predicted</span>}
      </div>
      <p className="key-sub">{m.unit} · {when}{future ? ' · predicted from data through Dec 31, 2025' : ''}</p>
      {style.bins.map((b, j) => row(j, b.color, b.label, style.counts[j]))}
      {row('nodata', null, 'No data', style.noData)}
      <div className="key-foot">
        <span>{style.shown} of {style.total} counties shown</span>
        {s.hidden.length > 0 && <button className="linkbtn" onClick={() => dispatch({ type: 'showAllBins' })}>Show all</button>}
      </div>
      <p className="hint">Click a color to hide or show those counties.</p>
    </div>
  );
}

/** Region quick picks and the full state list, collapsed by default because there are 49. */
function StatePicker() {
  const { s, bundle, dispatch } = useExplorer();
  const counts = useMemo(() => { const m = new Map<string, number>(); for (const c of bundle.counties) m.set(c.s, (m.get(c.s) ?? 0) + 1); return m; }, [bundle]);
  const all = s.states.length === STATE_CODES.length;
  const sameAs = (codes: string[]) => codes.length === s.states.length && codes.every(c => s.states.includes(c));
  return (
    <div className="lp-states">
      <div className="chips" role="group" aria-label="Regions">
        <button className="chip" aria-pressed={all} onClick={() => dispatch({ type: 'setStates', codes: [...STATE_CODES] })}>Whole country</button>
        {REGIONS.map(r => {
          const codes = r.states.filter(c => STATE_CODES.includes(c));
          return <button key={r.id} className="chip" aria-pressed={!all && sameAs(codes)} onClick={() => dispatch({ type: 'setStates', codes })}>{r.name}</button>;
        })}
      </div>
      <details>
        <summary>{all ? 'Pick states' : `${s.states.length} of ${STATE_CODES.length} states`}</summary>
        <div className="lp-links">
          <button className="linkbtn" onClick={() => dispatch({ type: 'setStates', codes: [...STATE_CODES] })}>All</button>
          {s.state && <button className="linkbtn" onClick={() => dispatch({ type: 'setStates', codes: [s.state!] })}>Only {STATES[s.state]}</button>}
        </div>
        <div className="chips" role="group" aria-label="States">
          {STATE_CODES.map(code => (
            <button key={code} className="chip" aria-pressed={s.states.includes(code)} onClick={() => dispatch({ type: 'toggleState', code })}>
              {STATES[code]} <small>{counts.get(code) ?? 0}</small>
            </button>
          ))}
        </div>
      </details>
    </div>
  );
}

const OPS: { id: Rule['op']; label: string }[] = [{ id: 'ge', label: 'at least' }, { id: 'le', label: 'at most' }, { id: 'between', label: 'between' }];
const ruleText = (r: Rule) => {
  const m = metric(r.metric), f = (v: number) => m.short(v);
  return r.op === 'ge' ? `${m.name} ≥ ${f(r.a)}` : r.op === 'le' ? `${m.name} ≤ ${f(r.a)}` : `${m.name} ${f(Math.min(r.a, r.b ?? r.a))} to ${f(Math.max(r.a, r.b ?? r.a))}`;
};

/** "Counties where": build filters on any layer, for the selected crop, season and date. */
function RuleBuilder({ style }: { style: MapStyle }) {
  const { s, bundle, i, t, dispatch } = useExplorer();
  const [id, setId] = useState<MetricId>(s.metric === 'insCause' ? 'anom' : s.metric);
  const [op, setOp] = useState<Rule['op']>('ge');
  const [a, setA] = useState(''); const [b, setB] = useState('');
  const m = metric(id);
  const spread = useMemo(() => valueSpread(bundle.counties, id, s.crop, i, t), [bundle, id, s.crop, i, t]);
  const inStates = useMemo(() => bundle.counties.filter(c => s.states.includes(c.s)).length, [bundle, s.states]);
  const add = () => {
    const x = Number(a), y = Number(b);
    if (!Number.isFinite(x) || (op === 'between' && !Number.isFinite(y))) return;
    dispatch({ type: 'addRule', rule: { metric: id, op, a: x, ...(op === 'between' ? { b: y } : {}) } });
    setA(''); setB('');
  };
  return (
    <>
      <p className="hint">Counties where:</p>
      <div className="rule-form">
        <select value={id} onChange={e => setId(e.target.value as MetricId)} aria-label="Layer">
          {CATEGORY_IDS.map(cat => (
            <optgroup key={cat} label={CATEGORIES[cat].name}>
              {METRIC_IDS.filter(x => metric(x).cat === cat && x !== 'insCause').map(x => <option key={x} value={x}>{metric(x).name}</option>)}
            </optgroup>
          ))}
        </select>
        <div className={`rule-row${op === 'between' ? ' two' : ''}`}>
          <select value={op} onChange={e => setOp(e.target.value as Rule['op'])} aria-label="Comparison">{OPS.map(o => <option key={o.id} value={o.id}>{o.label}</option>)}</select>
          <input type="number" inputMode="decimal" value={a} placeholder={spread ? `${m.short(spread.p50)}` : 'value'} onChange={e => setA(e.target.value)} onKeyDown={e => e.key === 'Enter' && add()} aria-label="Value" />
          {op === 'between' && <><small>and</small><input type="number" inputMode="decimal" value={b} placeholder={spread ? `${m.short(spread.p90)}` : 'value'} onChange={e => setB(e.target.value)} onKeyDown={e => e.key === 'Enter' && add()} aria-label="Upper value" /></>}
        </div>
        <div className="rule-row">
          <button type="button" className="btn" onClick={add} disabled={a === '' || (op === 'between' && b === '')}>Add filter</button>
          <small>{m.unit}{spread ? ` · most counties ${m.short(spread.p10)} to ${m.short(spread.p90)}` : ''}</small>
        </div>
      </div>
      {s.rules.length > 0 && (
        <>
          <ul className="rule-list" aria-label="Active filters">
            {s.rules.map((r, j) => <li key={j}><b>{ruleText(r)}</b><button type="button" onClick={() => dispatch({ type: 'removeRule', index: j })} aria-label={`Remove ${ruleText(r)}`}>×</button></li>)}
          </ul>
          <p className="rule-count">{style.shown.toLocaleString()} of {inStates.toLocaleString()} counties in the shown states match. <button className="linkbtn" onClick={() => dispatch({ type: 'clearRules' })}>Clear filters</button></p>
        </>
      )}
    </>
  );
}

export default function LayersPanel({ style, on3d }: { style: MapStyle; on3d: (on: boolean) => void }) {
  const { s, dispatch } = useExplorer();
  if (!s.layersOpen) {
    const m = metric(s.metric);
    return (
      <button className="layers-pill" onClick={() => dispatch({ type: 'layers', open: true })}>
        <LayersIcon />Layers <i style={{ background: CATEGORIES[m.cat].color }} />{m.name}
      </button>
    );
  }
  const bins = metric(s.metric).bins(s.crop);
  return (
    <aside className="float layers" aria-label="Layers">
      <div className="lp-head">
        <h2>Layers</h2>
        <button className="icon-btn" onClick={() => dispatch({ type: 'layers', open: false })} aria-label="Hide layers panel"><ChevronLeftIcon /></button>
      </div>
      <div className="lp-scroll">
        <div className="lp-sec"><h3>Color the map by</h3><Categories /></div>
        <div className="lp-sec"><h3>Key</h3><Key style={style} /></div>
        <div className="lp-sec">
          <h3>Height (3D)</h3>
          <label className="check"><input type="checkbox" checked={s.raised} onChange={e => on3d(e.target.checked)} /> Raise counties by this layer</label>
          <p className="hint">
            {s.metric === 'insCause'
              ? 'Causes of loss have no order, so counties stay flat for this layer.'
              : `Heights follow the key: “${bins[0].label}” is flat and “${bins[bins.length - 1].label}” is tallest.`}
          </p>
        </div>
        <div className="lp-sec">
          <h3>Filters</h3>
          <StatePicker />
          <div className="seg wide" role="group" aria-label="Crop">
            {CROPS.map(k => (
              <button key={k} aria-pressed={s.crop === k} onClick={() => dispatch({ type: 'crop', crop: k })}>{CROP_TITLE[k].replace('Winter ', '')}</button>
            ))}
          </div>
          <label className="check">
            <input type="checkbox" checked={s.reportedOnly} onChange={e => dispatch({ type: 'reportedOnly', on: e.target.checked })} /> Only counties with a reported yield
          </label>
          <p className="hint">Show only counties with:</p>
          {CONDITIONS.map(f => (
            <label key={f.id} className="check">
              <input type="checkbox" checked={s.conditions.includes(f.id)} onChange={() => dispatch({ type: 'condition', id: f.id })} /> {f.label}
            </label>
          ))}
          <RuleBuilder style={style} />
        </div>
        <MyFarmsSection />
        <div className="lp-sec">
          <h3>Map details</h3>
          {REFS.map(r => (
            <label key={r.id} className="check">
              <input type="checkbox" checked={s.refs[r.id]} onChange={e => dispatch({ type: 'ref', layer: r.id, on: e.target.checked })} /> {r.label}
            </label>
          ))}
        </div>
      </div>
    </aside>
  );
}
