// NOAA storm reports grouped into crop seasons. Counts are reported events, so a zero means none were reported.
import { LAST_OBSERVED_DAY, LAST_OBSERVED_YEAR, calendarSlot } from './daily';
import type { County, CropKey, StormEvent } from './types';

export const STORM_TYPES = ['Hail', 'Damaging wind', 'Tornado', 'Flood', 'Other'] as const;
/** Hail, wind, tornado and flood: the types that hurt crops. */
export const DAMAGING = [0, 1, 2, 3];

const DAY0 = Date.UTC(2000, 0, 1);
const DAY = 864e5;
// [start month, start day, end month, end day, starts the year before harvest]
const WINDOWS: Record<CropKey, [number, number, number, number, boolean]> = {
  C: [5, 1, 9, 30, false],
  S: [5, 1, 10, 31, false],
  G: [6, 1, 10, 31, false],
  W: [9, 1, 6, 30, true],
  T: [4, 15, 10, 31, false],
  R: [4, 1, 9, 30, false],
};

/** First and last day (days since 2000-01-01) of a crop's growing season in a harvest year. */
export function seasonDays(k: CropKey, year: number): [number, number] {
  const [sm, sd, em, ed, before] = WINDOWS[k];
  return [(Date.UTC(before ? year - 1 : year, sm - 1, sd) - DAY0) / DAY, (Date.UTC(year, em - 1, ed) - DAY0) / DAY];
}

export const eventDate = (e: StormEvent) => new Date(DAY0 + e[0] * DAY);

export interface StormSeason {
  byType: number[];
  damaging: number;
  cropDamage: number;
}

const cache = new WeakMap<County, Map<string, StormSeason>>();

/** Reported storms in a county during one crop season. Counties with no reports get zeros, not blanks. */
export function stormSeason(c: County, k: CropKey, year: number): StormSeason {
  let byCounty = cache.get(c);
  if (!byCounty) cache.set(c, (byCounty = new Map()));
  const key = `${k}${year}`;
  const hit = byCounty.get(key);
  if (hit) return hit;
  // Predicted seasons: the county's average storm season, written into the season file by pipeline/build_app.py
  if (year > LAST_OBSERVED_YEAR) {
    const m = c.sm?.[k]?.[year - 2000] ?? [0, 0, 0, 0, 0, 0];
    const s: StormSeason = { byType: m.slice(0, 5), damaging: m[0] + m[1] + m[2] + m[3], cropDamage: m[5] };
    byCounty.set(key, s);
    return s;
  }
  const [from, to] = seasonDays(k, year);
  const s: StormSeason = { byType: [0, 0, 0, 0, 0], damaging: 0, cropDamage: 0 };
  // Season counts come with the crop's season file; the report list itself only with the county detail.
  const pre = c.sm?.[k]?.[year - 2000];
  if (pre && !c.ev) {
    s.byType = pre.slice(0, 5); s.damaging = pre[0] + pre[1] + pre[2] + pre[3]; s.cropDamage = pre[5];
    byCounty.set(key, s);
    return s;
  }
  for (const e of c.ev ?? []) {
    if (e[0] < from || e[0] > to) continue;
    s.byType[e[1]]++;
    if (DAMAGING.includes(e[1])) s.damaging++;
    s.cropDamage += e[3];
  }
  byCounty.set(key, s);
  return s;
}

/** The individual reports in a crop season, oldest first. */
const weekly = new WeakMap<County, Float32Array>();
/** The average number of damaging storm reports in the 7 days up to this calendar date, over 2000-2025. */
export function typicalWeek(c: County, day: number) {
  let byDate = weekly.get(c);
  if (!byDate) {
    const counts = new Float32Array(366);
    for (const e of c.ev ?? []) if (e[0] <= LAST_OBSERVED_DAY && DAMAGING.includes(e[1])) counts[calendarSlot(e[0])]++;
    byDate = new Float32Array(366).map((_, s) => { let n = 0; for (let j = 0; j < 7; j++) n += counts[(s - j + 366) % 366]; return n / 26; });
    weekly.set(c, byDate);
  }
  return byDate[calendarSlot(day)];
}

// ---------- storm reports by year, for the map's "storms in the last 7 days" layer ----------

const stormYears = new Map<number, Record<string, StormEvent[]>>();
const stormPending = new Map<number, Promise<void>>();
const stormListeners = new Set<() => void>();

export function loadStormYear(year: number) {
  if (stormYears.has(year) || year < 2000 || year > LAST_OBSERVED_YEAR) return Promise.resolve();
  if (!stormPending.has(year)) {
    stormPending.set(year, fetch(`/data/storms/${year}.json`).then(r => { if (!r.ok) throw new Error(String(r.status)); return r.json(); })
      .then(j => { stormYears.set(year, j); stormListeners.forEach(l => l()); }).catch(() => { stormPending.delete(year); }));
  }
  return stormPending.get(year)!;
}
export const onStormYears = (l: () => void) => { stormListeners.add(l); return () => { stormListeners.delete(l); }; };

/** Damaging reports in the 7 days up to a day, from the county's own list or the year's file. Null until one is loaded. */
export function recentStorms(c: County, day: number) {
  const list = c.ev ?? stormYears.get(new Date(DAY0 + day * DAY).getUTCFullYear())?.[c.f];
  if (!list) return c.ev || stormYears.has(new Date(DAY0 + day * DAY).getUTCFullYear()) ? 0 : null;
  return list.filter(e => e[0] <= day && e[0] > day - 7 && DAMAGING.includes(e[1])).length;
}

export function seasonEvents(c: County, k: CropKey, year: number): StormEvent[] {
  const [from, to] = seasonDays(k, year);
  return (c.ev ?? []).filter(e => e[0] >= from && e[0] <= to);
}

export const money = (v: number) =>
  v >= 1e9 ? `$${(v / 1e9).toFixed(1)}B` : v >= 1e6 ? `$${(v / 1e6).toFixed(1)}M` : v >= 1e3 ? `$${Math.round(v / 1e3)}k` : `$${Math.round(v)}`;

/** Hail is reported in inches; wind in knots. */
export const magnitude = (e: StormEvent) => (e[2] == null ? '' : e[1] === 0 ? `${e[2]} in hail` : e[1] === 1 ? `${Math.round(e[2])} kt` : String(e[2]));
