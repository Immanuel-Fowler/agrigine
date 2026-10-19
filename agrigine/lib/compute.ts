import { binOf, type Bin } from './bins';
import { metric, type MetricId } from './metrics';
import type { ConditionId, Rule } from './state';
import { stormSeason } from './storms';
import type { DayContext } from './daily';
import type { County, CropKey, LngLat, StateCode } from './types';

export type BinKey = number | 'nodata';
export type CountyStatus = 'on' | 'nodata' | 'hidden' | 'out';

export interface CountyStyle {
  status: CountyStatus;
  value: number | null;
  bin: number;
  color: string | null;
  /** 0-1 share of the height layer's maximum. */
  height: number;
}

export interface Ring {
  f: string;
  ring: LngLat[];
}

export interface MapStyle {
  byFips: Map<string, CountyStyle>;
  active: Ring[];
  ghost: Ring[];
  bins: Bin[];
  counts: number[];
  noData: number;
  shown: number;
  total: number;
}

export interface StyleInput {
  metric: MetricId;
  raised: boolean;
  crop: CropKey;
  yearIndex: number;
  states: StateCode[];
  reportedOnly: boolean;
  conditions: ConditionId[];
  rules: Rule[];
  hidden: BinKey[];
  /** The selected date, for day-by-day layers. */
  t?: DayContext;
  /** Counties with one of the signed-in farmer's farms, for the "my farms" filter. */
  farmFips?: Set<string>;
}

/** Whether a county passes every "show only" filter and every user-built rule for this crop and season. */
function meets(c: County, k: CropKey, i: number, conditions: ConditionId[], rules: Rule[], t?: DayContext, farmFips?: Set<string>) {
  for (const id of conditions) {
    if (id === 'myFarms' && !farmFips?.has(c.f)) return false;
    if (id === 'drought' && !((c.d[k]?.wk[i] ?? 0) >= 4)) return false;
    if (id === 'storms' && stormSeason(c, k, 2000 + i).damaging < 1) return false;
    if (id === 'longRecord' && [...(c.d[k]?.st ?? '')].filter(x => x === 'r').length < 15) return false;
  }
  for (const r of rules) {
    const v = metric(r.metric).get(c, k, i, t);
    if (v == null) return false;
    if (r.op === 'ge' ? v < r.a : r.op === 'le' ? v > r.a : v < Math.min(r.a, r.b ?? r.a) || v > Math.max(r.a, r.b ?? r.a)) return false;
  }
  return true;
}

/** Rough spread of a layer's values across the shown counties, to suggest a sensible number for a rule. */
export function valueSpread(counties: County[], id: MetricId, k: CropKey, i: number, t?: DayContext) {
  const m = metric(id), vals: number[] = [];
  for (const c of counties) { const v = m.get(c, k, i, t); if (v != null) vals.push(v); }
  if (vals.length < 5) return null;
  vals.sort((a, b) => a - b);
  const q = (p: number) => vals[Math.min(vals.length - 1, Math.floor(p * vals.length))];
  return { n: vals.length, p10: q(0.1), p50: q(0.5), p90: q(0.9) };
}

export const ringsOf = (counties: County[]): Ring[] => counties.flatMap(c => c.p.map(ring => ({ f: c.f, ring })));

/**
 * Colors, heights and key counts for one view of the map. Counties outside the state or yield filters
 * are "out"; counties in a key band the user switched off are "hidden". Both draw as a gray ghost.
 */
export function computeStyle(counties: County[], rings: Ring[], s: StyleInput): MapStyle {
  const m = metric(s.metric);
  // Heights follow the key: the first band is flat and the last is tallest. Causes of loss have no order, so they stay flat.
  const ordered = s.raised && s.metric !== 'insCause';
  const k = s.crop, i = s.yearIndex;
  const bins = m.bins(k), counts = bins.map(() => 0);
  const hidden = new Set<BinKey>(s.hidden), states = new Set(s.states);
  const byFips = new Map<string, CountyStyle>();
  let noData = 0, shown = 0, total = 0;

  for (const c of counties) {
    let status: CountyStatus, value: number | null = null, bin = -1, hv = 0;
    const yieldOk = !s.reportedOnly || c.d[k]?.st[i] === 'r' || c.d[k]?.st[i] === 'p';
    if (!states.has(c.s) || !yieldOk || !meets(c, k, i, s.conditions, s.rules, s.t, s.farmFips)) status = 'out';
    else {
      total++;
      value = m.get(c, k, i, s.t);
      if (value == null) {
        noData++;
        status = hidden.has('nodata') ? 'hidden' : 'nodata';
      } else {
        bin = bins.indexOf(binOf(bins, value));
        counts[bin]++;
        status = hidden.has(bin) ? 'hidden' : 'on';
      }
      if (status === 'on' && ordered && bins.length > 1) hv = 0.04 + (0.96 * bin) / (bins.length - 1);
      if (status !== 'hidden') shown++;
    }
    byFips.set(c.f, { status, value, bin, color: bin >= 0 ? bins[bin].color : null, height: hv });
  }

  const active: Ring[] = [], ghost: Ring[] = [];
  for (const r of rings) {
    const st = byFips.get(r.f)!.status;
    (st === 'on' || st === 'nodata' ? active : ghost).push(r);
  }
  return { byFips, active, ghost, bins, counts, noData, shown, total };
}
