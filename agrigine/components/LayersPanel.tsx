'use client';
// The Layers panel, in the order a visit happens: where and what (place, crop, when), then the layer (search, pinned
// and recent layers, one list grouped by category and by what the layer measures), then "show only" (every active
// filter as a chip, plus the conditions and the rule builder), the key, your farms, and the map details tucked away.
import Link from 'next/link';
import { CROPS, CROP_NAME, CROP_TITLE, STATES, STATE_CODES } from '@/lib/constants';
import type { MapStyle } from '@/lib/compute';
import { CROP_KEY, CROP_LABEL } from '@/lib/farmcsv';
import { savedModelValue } from '@/lib/farmmodel';
import { modelName } from '@/lib/farms';
import { num } from '@/lib/format';
import { CATEGORIES, CATEGORY_IDS, METRIC_IDS, metric, scopeOf, type CategoryId, type MetricId } from '@/lib/metrics';
import { formatDay, isPredictedDay, isPredictedYear, seasonYearOf } from '@/lib/daily';
import { usePredict } from '@/lib/predict';
import { REGIONS, type ConditionId, type RefLayer, type Rule } from '@/lib/state';
import { valueSpread } from '@/lib/compute';
import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore, type ReactNode } from 'react';
import { useExplorer } from './explorer-context';
import { CategoryIcon, ChevronLeftIcon, LayersIcon } from './icons';

const CONDITIONS: { id: ConditionId; label: string; hint: string }[] = [
  { id: 'drought', label: 'Severe drought this season', hint: '4 or more weeks in D2 or worse' },
  { id: 'storms', label: 'Hit by damaging storms', hint: 'at least one hail, wind, tornado or flood report this season' },
  { id: 'longRecord', label: 'Long yield record', hint: '15 or more reported seasons' },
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

/** Season layers first (most visits start there), then day-by-day, then the layers that never change. */
const SCOPES: { key: ReturnType<typeof scopeOf>; label: string }[] = [
  { key: 'This season or year', label: 'This season' },
  { key: 'On this date', label: 'On this date' },
  { key: 'Fixed', label: 'Does not change' },
];
const MAX_QUICK = 7;
const DEFAULT_PINS: MetricId[] = ['yield', 'wk', 'rain'];

/** Lists kept in this browser (pinned and recent layers): localStorage when it works, memory otherwise; read through
 * a store subscription so the server render and the first client render agree. */
const memStore = new Map<string, string>();
const parsed = new Map<string, { raw: string | null; ids: MetricId[] }>();
const storeListeners = new Set<() => void>();
const readRaw = (key: string) => { try { return localStorage.getItem(key) ?? memStore.get(key) ?? null; } catch { return memStore.get(key) ?? null; } };
function readIds(key: string, initial: MetricId[]): MetricId[] {
  const raw = readRaw(key), hit = parsed.get(key);
  if (hit && hit.raw === raw) return hit.ids;
  let ids = initial;
  if (raw) { try { ids = (JSON.parse(raw) as string[]).filter((id): id is MetricId => (METRIC_IDS as string[]).includes(id)); } catch { /* bad value: defaults */ } }
  parsed.set(key, { raw, ids });
  return ids;
}
function useStoredIds(key: string, initial: MetricId[]): [MetricId[], (v: MetricId[]) => void] {
  const ids = useSyncExternalStore(cb => { storeListeners.add(cb); return () => { storeListeners.delete(cb); }; }, () => readIds(key, initial), () => initial);
  const set = useCallback((v: MetricId[]) => {
    const raw = JSON.stringify(v); memStore.set(key, raw);
    try { localStorage.setItem(key, raw); } catch { /* keep it in memory */ }
    storeListeners.forEach(l => l());
  }, [key]);
  return [ids, set];
}

/** Why a layer has nothing to show right now, or null when it is live. */
function useOffReason() {
  const { s, bundle } = useExplorer();
  const { index } = usePredict();
  const noSat = useMemo(() => !bundle.counties.some(c => c.md), [bundle]);
  return useCallback((id: MetricId): string | null => {
    const m = metric(id);
    if (m.cat === 'sat' && noSat) return 'Greenness waits for the satellite pull (MODIS)';
    if (id === 'pFrost' && index && !index.static) return 'Frost risk by date is not published yet';
    if (!index?.daily) return null;
    const ch = index.daily.channels;
    if ((id === 'pDrought4' || id === 'pDrought8') && !ch.includes('drought_4w')) return 'The drought model has not been published yet';
    if (id === 'pYield' && !ch.includes(`yield_${s.crop}`)) return `The in-season nowcast for ${CROP_NAME[s.crop]} is not published yet; 2026–2028 still show the trend`;
    if (id === 'pLoss' && !ch.includes(`loss_${s.crop}`)) return `The loss warning for ${CROP_NAME[s.crop]} is not published yet`;
    return null;
  }, [index, noSat, s.crop]);
}

/** Place, crop and the date or season every layer is read at. */
function WhereAndWhat() {
  const { s, dispatch } = useExplorer();
  const m = metric(s.metric);
  const when = m.kind === 'daily' ? [formatDay(s.day), isPredictedDay(s.day) ? 'predicted day' : 'day on the dial']
    : m.fixed ? ['Any year', 'this layer does not change']
    : [`${CROP_NAME[s.crop]} ${s.year}`, isPredictedYear(s.year) ? 'predicted season' : 'season'];
  return (
    <div className="lp-sec">
      <StatePicker />
      <div className="seg wide" role="group" aria-label="Crop">
        {CROPS.map(k => (
          <button key={k} aria-pressed={s.crop === k} onClick={() => dispatch({ type: 'crop', crop: k })}>{CROP_TITLE[k].replace('Winter ', '')}</button>
        ))}
      </div>
      <div className="lp-when"><b>{when[0]}</b><span>{when[1]}</span></div>
    </div>
  );
}

/** Find a layer: search, pinned and recent layers, a category and a scope, and the rows that fit without scrolling. */
const MAX_RESULTS = 12;
function LayerPicker() {
  const { s, dispatch } = useExplorer();
  const off = useOffReason();
  const [q, setQ] = useState('');
  const [cat, setCat] = useState<CategoryId | 'all'>(metric(s.metric).cat);
  const [scope, setScope] = useState<ReturnType<typeof scopeOf>>(scopeOf(metric(s.metric)));
  const [pins, setPins] = useStoredIds('ag.pins', DEFAULT_PINS);
  const [recent, setRecent] = useStoredIds('ag.recent', []);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = document.activeElement as HTMLElement | null;
      if (e.key === '/' && !(el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT' || el.isContentEditable))) { e.preventDefault(); input.current?.focus(); }
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, []);
  const pick = (id: MetricId) => {
    if (off(id)) return;
    dispatch({ type: 'metric', id });
    setRecent([id, ...recent.filter(r => r !== id)].slice(0, 4));
  };
  const togglePin = (id: MetricId) => setPins(pins.includes(id) ? pins.filter(p => p !== id) : [...pins, id]);
  const query = q.trim().toLowerCase();
  const quick = [...pins, ...recent.filter(r => !pins.includes(r))].filter(id => !off(id)).slice(0, MAX_QUICK);
  const row = (id: MetricId) => {
    const m = metric(id), reason = off(id), pinned = pins.includes(id);
    return (
      <div key={id} className={`lrow${reason ? ' off' : ''}`} style={{ ['--cc' as string]: CATEGORIES[m.cat].color }} aria-current={s.metric === id}>
        <span className="dot" />
        <button type="button" className="pick" onClick={() => pick(id)} aria-disabled={!!reason} title={reason ?? m.unit}>
          <span className="nm">{m.name}{m.predicted && <span className="tag pred">Predicted</span>}</span>
          <span className="un">{reason ?? m.unit}</span>
        </button>
        <span className="ramp">{!reason && m.bins(s.crop).slice(0, 6).map((b, j) => <i key={j} style={{ background: b.color }} />)}</span>
        <button type="button" className="star" aria-pressed={pinned} disabled={!!reason} aria-label={`${pinned ? 'Unpin' : 'Pin'} ${m.name}`} onClick={() => togglePin(id)}>★</button>
      </div>
    );
  };
  let body: ReactNode;
  if (query) {
    const hits = METRIC_IDS.filter(id => `${metric(id).name} ${metric(id).unit} ${CATEGORIES[metric(id).cat].name}`.toLowerCase().includes(query));
    body = !hits.length ? <p className="hint">No layer matches “{q.trim()}”.</p>
      : <div className="lgrp">{hits.slice(0, MAX_RESULTS).map(row)}{hits.length > MAX_RESULTS && <p className="hint">{hits.length - MAX_RESULTS} more match; type a bit more.</p>}</div>;
  } else if (cat === 'all') {
    // One row per group: how many layers it holds, and which one is on the map.
    body = (
      <div className="lgrp">
        {CATEGORY_IDS.map(c => {
          const ids = METRIC_IDS.filter(id => metric(id).cat === c), live = ids.filter(id => !off(id)).length, onMap = ids.includes(s.metric);
          return (
            <div key={c} className="lrow" style={{ ['--cc' as string]: CATEGORIES[c].color }} aria-current={onMap}>
              <span className="dot" />
              <button type="button" className="pick" onClick={() => { setCat(c); if (onMap) setScope(scopeOf(metric(s.metric))); }}>
                <span className="nm">{CATEGORIES[c].name}</span>
                <span className="un">{onMap ? `on the map: ${metric(s.metric).name}` : `${live} layer${live === 1 ? '' : 's'}${live < ids.length ? ` live, ${ids.length - live} waiting` : ''}`}</span>
              </button>
              <span className="ramp" /><span />
            </div>
          );
        })}
      </div>
    );
  } else {
    const inCat = METRIC_IDS.filter(id => metric(id).cat === cat);
    const ids = inCat.filter(id => scopeOf(metric(id)) === scope);
    const live = ids.filter(id => !off(id)).length;
    body = (
      <>
        <div className="seg wide small" role="group" aria-label="When the layer is measured">
          {SCOPES.map(sc => { const n = inCat.filter(id => scopeOf(metric(id)) === sc.key).length; return n ? <button key={sc.key} aria-pressed={scope === sc.key} onClick={() => setScope(sc.key)}>{sc.label} <small>{n}</small></button> : null; })}
        </div>
        {!ids.length ? <p className="hint">No {CATEGORIES[cat].name.toLowerCase()} layer is measured {SCOPES.find(x => x.key === scope)?.label.toLowerCase()}.</p>
          : <div className="lgrp">{live < ids.length && <h4><span>{SCOPES.find(x => x.key === scope)?.label}</span><small>{live} of {ids.length} live here</small></h4>}{ids.map(row)}</div>}
      </>
    );
  }
  return (
    <div className="lp-sec">
      <div className="lp-search">
        <input ref={input} type="search" value={q} onChange={e => setQ(e.target.value)} placeholder="Find a layer: yield, frost, hail…" aria-label="Find a layer" autoComplete="off" />
        <kbd>/</kbd>
      </div>
      {quick.length > 0 && !query && (
        <div className="lp-pins" aria-label="Pinned and recent layers">
          {quick.map(id => (
            <button key={id} type="button" className="pinchip" aria-pressed={s.metric === id} title={pins.includes(id) ? 'Pinned' : 'Recent'} onClick={() => pick(id)}>
              <i style={{ background: CATEGORIES[metric(id).cat].color }} />{pins.includes(id) ? '★ ' : ''}{metric(id).name}
            </button>
          ))}
        </div>
      )}
      {!query && (
        <div className="lp-cats" role="group" aria-label="Layer group">
          <button type="button" aria-pressed={cat === 'all'} onClick={() => setCat('all')}><i style={{ background: 'var(--line-2)' }} />All</button>
          {CATEGORY_IDS.map(c => (
            <button key={c} type="button" aria-pressed={cat === c} onClick={() => { setCat(c); const first = METRIC_IDS.find(id => metric(id).cat === c); if (first && !METRIC_IDS.some(id => metric(id).cat === c && scopeOf(metric(id)) === scope)) setScope(scopeOf(metric(first))); }}><i style={{ background: CATEGORIES[c].color }} />{CATEGORIES[c].name}</button>
          ))}
        </div>
      )}
      {body}
    </div>
  );
}

const OPS: { id: Rule['op']; label: string }[] = [{ id: 'ge', label: 'at least' }, { id: 'le', label: 'at most' }, { id: 'between', label: 'between' }];
const ruleText = (r: Rule) => {
  const m = metric(r.metric), f = (v: number) => m.short(v);
  return r.op === 'ge' ? `${m.name} ≥ ${f(r.a)}` : r.op === 'le' ? `${m.name} ≤ ${f(r.a)}` : `${m.name} ${f(Math.min(r.a, r.b ?? r.a))} to ${f(Math.max(r.a, r.b ?? r.a))}`;
};

/** Every active filter as a chip you can clear: conditions, reported-only, hidden key bands, built rules. */
function ActiveFilters({ style }: { style: MapStyle }) {
  const { s, dispatch } = useExplorer();
  const chips: { label: string; undo: () => void }[] = [];
  for (const id of s.conditions) {
    chips.push({ label: id === 'myFarms' ? 'Only counties with my farms' : CONDITIONS.find(c => c.id === id)?.label ?? id, undo: () => dispatch({ type: 'condition', id }) });
  }
  if (s.reportedOnly) chips.push({ label: 'Reported yield only', undo: () => dispatch({ type: 'reportedOnly', on: false }) });
  s.rules.forEach((r, j) => chips.push({ label: ruleText(r), undo: () => dispatch({ type: 'removeRule', index: j }) }));
  for (const key of s.hidden) chips.push({ label: `Hiding ${key === 'nodata' ? 'no data' : style.bins[key as number]?.label ?? String(key)}`, undo: () => dispatch({ type: 'toggleBin', bin: key }) });
  const clearAll = () => {
    for (const id of s.conditions) dispatch({ type: 'condition', id });
    if (s.reportedOnly) dispatch({ type: 'reportedOnly', on: false });
    dispatch({ type: 'clearRules' }); dispatch({ type: 'showAllBins' });
  };
  if (!chips.length) return <p className="hint">All counties shown. Tick a condition, build a rule, or click a band in the key.</p>;
  return (
    <div className="lp-active" aria-label="Active filters">
      {chips.map(c => (
        <span key={c.label} className="achip">{c.label}<button type="button" aria-label={`Remove ${c.label}`} onClick={c.undo}>×</button></span>
      ))}
      <button type="button" className="linkbtn" onClick={clearAll}>Clear all</button>
    </div>
  );
}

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
    <details className="lp-details">
      <summary>Counties where a layer is…</summary>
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
      {s.rules.length > 0 && <p className="rule-count">{style.shown.toLocaleString()} of {inStates.toLocaleString()} counties in the shown states match.</p>}
    </details>
  );
}

/** Show only: the active filters, the conditions, and the rule builder. */
function ShowOnly({ style }: { style: MapStyle }) {
  const { s, dispatch } = useExplorer();
  return (
    <div className="lp-sec">
      <ActiveFilters style={style} />
      <label className="check">
        <input type="checkbox" checked={s.reportedOnly} onChange={e => dispatch({ type: 'reportedOnly', on: e.target.checked })} />
        <span>Reported a yield this season<small>NASS published a yield for the crop</small></span>
      </label>
      {CONDITIONS.map(f => (
        <label key={f.id} className="check">
          <input type="checkbox" checked={s.conditions.includes(f.id)} onChange={() => dispatch({ type: 'condition', id: f.id })} />
          <span>{f.label}<small>{f.hint}</small></span>
        </label>
      ))}
      <RuleBuilder style={style} />
    </div>
  );
}

/** The signed-in farmer's farms and saved models: show them on the map, filter to their counties, jump to one. */
function MyFarmsSection() {
  const { s, bundle, byFips, myFarms, dispatch, selectCounty } = useExplorer();
  return (
    <div className="lp-sec">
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

type PanelTab = 'what' | 'layer' | 'only' | 'key' | 'farms' | 'map';
const TABS: { id: PanelTab; label: string }[] = [
  { id: 'what', label: 'Where' }, { id: 'layer', label: 'Layer' }, { id: 'only', label: 'Filters' }, { id: 'key', label: 'Key' }, { id: 'farms', label: 'Farms' }, { id: 'map', label: 'Map' },
];

export default function LayersPanel({ style, on3d }: { style: MapStyle; on3d: (on: boolean) => void }) {
  const { s, dispatch } = useExplorer();
  const [tab, setTab] = useState<PanelTab>('layer');
  if (!s.layersOpen) {
    const m = metric(s.metric);
    return (
      <button className="layers-pill" onClick={() => dispatch({ type: 'layers', open: true })}>
        <LayersIcon />Layers <i style={{ background: CATEGORIES[m.cat].color }} />{m.name}
      </button>
    );
  }
  const m = metric(s.metric), bins = m.bins(s.crop);
  const filters = s.conditions.length + s.rules.length + s.hidden.length + (s.reportedOnly ? 1 : 0);
  return (
    <aside className="float layers" aria-label="Layers">
      <div className="lp-head">
        <h2>Layers</h2>
        <button className="icon-btn" onClick={() => dispatch({ type: 'layers', open: false })} aria-label="Hide layers panel"><ChevronLeftIcon /></button>
      </div>
      <div className="lp-tabs" role="tablist" aria-label="Layers panel sections">
        {TABS.map(x => (
          <button key={x.id} role="tab" aria-selected={tab === x.id} onClick={() => setTab(x.id)}>
            {x.label}{x.id === 'only' && filters > 0 && <span className="lp-badge">{filters}</span>}{x.id === 'layer' && <i style={{ background: CATEGORIES[m.cat].color }} />}
          </button>
        ))}
      </div>
      <p className="lp-now"><b>{m.name}</b> · {CROP_NAME[s.crop]} · {m.kind === 'daily' ? formatDay(s.day) : m.fixed ? 'any year' : s.year}</p>
      <div className="lp-scroll" role="tabpanel">
        {tab === 'what' && <WhereAndWhat />}
        {tab === 'layer' && <LayerPicker />}
        {tab === 'only' && <ShowOnly style={style} />}
        {tab === 'key' && <Key style={style} />}
        {tab === 'farms' && <MyFarmsSection />}
        {tab === 'map' && (
          <div className="lp-sec">
            {REFS.map(r => (
              <label key={r.id} className="check">
                <input type="checkbox" checked={s.refs[r.id]} onChange={e => dispatch({ type: 'ref', layer: r.id, on: e.target.checked })} /> {r.label}
              </label>
            ))}
            <label className="check"><input type="checkbox" checked={s.raised} onChange={e => on3d(e.target.checked)} /> Raise counties by this layer (3D)</label>
            <p className="hint">
              {s.metric === 'insCause'
                ? 'Causes of loss have no order, so counties stay flat for this layer.'
                : `Heights follow the key: “${bins[0].label}” is flat and “${bins[bins.length - 1].label}” is tallest.`}
            </p>
          </div>
        )}
      </div>
    </aside>
  );
}
