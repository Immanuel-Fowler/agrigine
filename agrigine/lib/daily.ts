'use client';
// Dates and day-by-day weather. A "day" is a whole number of days since 2000-01-01 (UTC).
// Daily weather is split by year and channel (pipeline/build_app.py): the map loads the channel it colors by for the
// year on the dial, and a county's profile loads that county's own file with every channel for every year.
import { useEffect, useState } from 'react';
import { DATA_URL, dataIndex } from './data';
import { seasonDays } from './storms';
import type { PredictData } from './predict';
import type { County, CropKey } from './types';

export const DAY_MS = 864e5;
const EPOCH = Date.UTC(2000, 0, 1);
export const FIRST_YEAR = 2000;
/** The dial runs three years past the records: the season files carry 2026–2028 from models/ (status letter p). */
export const LAST_YEAR = 2028;
export const LAST_OBSERVED_YEAR = 2025;

export const dayOf = (y: number, m: number, d: number) => Math.round((Date.UTC(y, m - 1, d) - EPOCH) / DAY_MS);
export const dateOf = (day: number) => new Date(EPOCH + day * DAY_MS);
export const FIRST_DAY = dayOf(FIRST_YEAR, 1, 1);
export const LAST_DAY = dayOf(LAST_YEAR, 12, 31);
export const LAST_OBSERVED_DAY = dayOf(LAST_OBSERVED_YEAR, 12, 31);
/** True for dates after the records end, whose values are predictions. */
export const isPredictedDay = (day: number) => day > LAST_OBSERVED_DAY;
export const isPredictedYear = (year: number) => year > LAST_OBSERVED_YEAR;
export const yearOf = (day: number) => dateOf(day).getUTCFullYear();
export const isLeap = (y: number) => (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0;
export const daysIn = (y: number) => (isLeap(y) ? 366 : 365);
/** Position of the day inside its calendar year, 0-based. */
export const dayIndex = (day: number) => day - dayOf(yearOf(day), 1, 1);
/** Position on a leap-year calendar (0-365), used for normals so Feb 29 has a slot. */
export const calendarSlot = (day: number) => {
  const d = dateOf(day);
  return dayOf(2000, d.getUTCMonth() + 1, d.getUTCDate());
};
export const clampDay = (day: number) => Math.max(FIRST_DAY, Math.min(LAST_DAY, Math.round(day)));

export const formatDay = (day: number, opts: Intl.DateTimeFormatOptions = { month: 'short', day: 'numeric', year: 'numeric' }) =>
  dateOf(day).toLocaleDateString('en-US', { ...opts, timeZone: 'UTC' });
export const isoDay = (day: number) => dateOf(day).toISOString().slice(0, 10);
export const parseIsoDay = (s: string | null) => {
  const m = s?.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  return m ? clampDay(dayOf(+m[1], +m[2], +m[3])) : null;
};

const MONTH_NAMES = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'];
const monthOf = (w: string) => { const j = MONTH_NAMES.indexOf(w.slice(0, 3).toLowerCase()); return j < 0 ? null : j + 1; };

/**
 * A date someone typed, as days since 2000-01-01, or null if it isn't a date. Not clamped: the caller decides what
 * to do with dates outside the records. Understands 7/15/2012, 2012-07-15, July 15 2012, 15 July 2012, Jul 2012,
 * a bare year (keeps the current month and day) and "today".
 */
export function parseTypedDate(text: string, current: number): number | null {
  const s = text.trim().toLowerCase().replace(/(\d)(st|nd|rd|th)\b/g, '$1').replace(/,/g, ' ').replace(/\s+/g, ' ');
  if (!s) return null;
  const real = (y: number, m: number, d: number) => {
    const t = new Date(Date.UTC(y, m - 1, d));
    return y >= 1000 && t.getUTCFullYear() === y && t.getUTCMonth() === m - 1 && t.getUTCDate() === d ? dayOf(y, m, d) : null;
  };
  const year = (v: string) => (v.length === 2 ? 2000 + Number(v) : Number(v));
  if (s === 'today' || s === 'now') { const t = new Date(); return real(t.getFullYear(), t.getMonth() + 1, t.getDate()); }
  let m: RegExpMatchArray | null;
  if ((m = s.match(/^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/))) return real(+m[1], +m[2], +m[3]);
  if ((m = s.match(/^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2}|\d{4})$/))) return real(year(m[3]), +m[1], +m[2]);
  if ((m = s.match(/^([a-z]+)\.? (\d{1,2}) (\d{4})$/)) && monthOf(m[1])) return real(+m[3], monthOf(m[1])!, +m[2]);
  if ((m = s.match(/^(\d{1,2}) ([a-z]+)\.? (\d{4})$/)) && monthOf(m[2])) return real(+m[3], monthOf(m[2])!, +m[1]);
  if ((m = s.match(/^([a-z]+)\.? (\d{4})$/)) && monthOf(m[1])) return real(+m[2], monthOf(m[1])!, 1);
  if ((m = s.match(/^(\d{4})$/))) {
    const c = dateOf(current);
    return real(+m[1], c.getUTCMonth() + 1, Math.min(c.getUTCDate(), 28)) ?? null;
  }
  return null;
}

/** The harvest year whose growing season a date belongs to. Winter wheat planted in the fall counts toward next year. */
export function seasonYearOf(day: number, k: CropKey) {
  const d = dateOf(day), y = d.getUTCFullYear();
  return Math.max(FIRST_YEAR, Math.min(LAST_YEAR, k === 'W' && d.getUTCMonth() + 1 >= 9 ? y + 1 : y));
}

/** The same calendar date in another season, used when a season chart is clicked. */
export function sameDateInSeason(day: number, seasonYear: number, k: CropKey) {
  const d = dateOf(day), m = d.getUTCMonth() + 1, y = k === 'W' && m >= 9 ? seasonYear - 1 : seasonYear;
  return clampDay(dayOf(y, m, Math.min(d.getUTCDate(), m === 2 && !isLeap(y) ? 28 : 31)));
}

/** "Day 75 of 153 of the corn season", or where the date sits outside it. */
export function seasonProgress(day: number, k: CropKey) {
  const [from, to] = seasonDays(k, seasonYearOf(day, k));
  if (day < from) return { inSeason: false, label: `Before planting; the season starts ${formatDay(from, { month: 'short', day: 'numeric' })}` };
  if (day > to) return { inSeason: false, label: 'After harvest; the season has ended' };
  return { inSeason: true, label: `Day ${day - from + 1} of ${to - from + 1} of the season` };
}

// ---------- daily weather files ----------
// Channels: the first six from NOAA nClimGrid-Daily, the rest from NASA POWER (pipeline/power.py).

export const CH = { tmax: 0, tmin: 1, pcpn: 2, rain7: 3, rain30: 4, dry: 5, vpd: 6, et0: 7, srad: 8, wind: 9, rh: 10, wb30: 11, soil: 12 } as const;
export type Channel = keyof typeof CH;
export const CHANNEL_NAMES = Object.keys(CH) as Channel[];
const SCALE = [10, 10, 10, 10, 1, 1, 100, 10, 1, 10, 1, 1, 1];
const NORMAL = { rain30: 0, tmax: 1, vpd: 2, wb30: 3, soil: 4 } as const;
const NORMAL_SCALE = [1, 10, 100, 1, 1];
const MISSING = -32768;
const ALL_DAYS = dayOf(LAST_OBSERVED_YEAR, 12, 31) - FIRST_DAY + 1;

/** One year's loaded channels, each [county][day of year]. */
const years = new Map<number, Map<Channel, Int16Array>>();
const pending = new Map<string, Promise<void>>();
/** One county's every channel for every year, [channel][day since 2000-01-01]. */
const countyDaily = new Map<string, Int16Array>();
let normals: Int16Array | null = null;
let normalsPending: Promise<void> | null = null;
let version = 0;
const listeners = new Set<() => void>();
const bump = () => { version++; listeners.forEach(l => l()); };

const fetchBin = (url: string) => fetch(url).then(r => { if (!r.ok) throw new Error(`${url}: ${r.status}`); return r.arrayBuffer(); }).then(b => new Int16Array(b));

/** Years with daily files: the records, plus the predicted years the index lists. */
const hasDailyFiles = (year: number) => year >= FIRST_YEAR && (year <= LAST_OBSERVED_YEAR || (dataIndex()?.dailyPredicted ?? []).includes(year));

function loadChannel(year: number, ch: Channel) {
  if (!hasDailyFiles(year) || years.get(year)?.has(ch)) return Promise.resolve();
  const key = `${year}/${ch}`;
  if (!pending.has(key)) {
    pending.set(key, fetchBin(`${DATA_URL}/daily/${year}/${ch}.bin`)
      .then(a => { if (!years.has(year)) years.set(year, new Map()); years.get(year)!.set(ch, a); bump(); })
      .catch(() => { pending.delete(key); }));
  }
  return pending.get(key)!;
}

function loadNormals() {
  normalsPending ??= fetchBin(`${DATA_URL}/daily/normals.bin`).then(a => { normals = a; bump(); }).catch(() => { normalsPending = null; });
  return normalsPending;
}

/** A county's daily weather for every year, for profiles and reports. */
export function loadCountyDaily(fips: string) {
  if (countyDaily.has(fips)) return Promise.resolve();
  const key = `c/${fips}`;
  if (!pending.has(key)) {
    pending.set(key, fetchBin(`${DATA_URL}/county/${fips}.daily.bin`).then(a => { countyDaily.set(fips, a); bump(); }).catch(() => { pending.delete(key); }));
  }
  return pending.get(key)!;
}

/** A year's files for the given channels and the normals, for code outside a component (the report CSV export). */
export async function loadDailyYear(year: number, channels: readonly Channel[]) {
  await Promise.all([loadNormals(), ...channels.map(ch => loadChannel(year, ch))]);
  return { data: years.get(year) ?? null, normals };
}


/**
 * The selected year's daily weather for the channels the screen reads (null entries while they load), with the
 * years either side fetched ahead. Re-renders as files arrive.
 */
export function useDaily(year: number, channels: readonly Channel[] = []) {
  const [, rerender] = useState(0);
  const key = channels.join(',');
  useEffect(() => {
    const l = () => rerender(n => n + 1);
    listeners.add(l);
    loadNormals();
    for (const ch of channels) { loadChannel(year, ch); loadChannel(year - 1, ch); loadChannel(year + 1, ch); }
    return () => { listeners.delete(l); };
  }, [year, key]); // eslint-disable-line react-hooks/exhaustive-deps
  return { data: years.get(year) ?? null, normals, version };
}

/** Loads a county's own daily file and re-renders when it arrives. */
export function useCountyDaily(fips: string | null | undefined) {
  const [, rerender] = useState(0);
  useEffect(() => {
    const l = () => rerender(n => n + 1);
    listeners.add(l);
    if (fips) loadCountyDaily(fips);
    loadNormals();
    return () => { listeners.delete(l); };
  }, [fips]);
  return fips ? countyDaily.get(fips) ?? null : null;
}

/** Everything a day-by-day layer needs to read one county on one date. */
export interface DayContext {
  day: number;
  index: number; // position in the year file
  slot: number; // position in normals
  days: number; // days in the year file
  counties: number;
  order: Map<string, number>;
  data: Map<Channel, Int16Array> | null;
  normals: Int16Array | null;
  /** Day-by-day predictions for the year (lib/predict.ts), when loaded. */
  p?: PredictData;
}

export function dayContext(day: number, order: Map<string, number>, data: Map<Channel, Int16Array> | null, normalsData: Int16Array | null, p?: PredictData): DayContext {
  return { day, index: dayIndex(day), slot: calendarSlot(day), days: daysIn(yearOf(day)), counties: order.size, order, data, normals: normalsData, p };
}

/** A county's value for one channel on the context's day, or another day of the same year. */
export function dayValue(t: DayContext | undefined, ch: Channel, c: County, index = t?.index ?? 0) {
  if (!t) return null;
  // Past the records without a predicted-year file loaded: the normal for the date where a channel has one.
  const wanted = t.day - t.index + index;
  if (wanted > LAST_OBSERVED_DAY && !t.data?.has(ch)) return ch in NORMAL ? normalValue(t, ch as keyof typeof NORMAL, c, calendarSlot(wanted)) : null;
  const yearData = t.data?.get(ch);
  if (yearData) {
    const ci = t.order.get(c.f);
    if (ci == null) return null;
    const v = yearData[ci * t.days + index];
    return v === MISSING || v === undefined ? null : v / SCALE[CH[ch]];
  }
  // The county's own file, when its profile or report has loaded it.
  const own = countyDaily.get(c.f);
  if (!own) return null;
  const at = t.day - t.index + index - FIRST_DAY;
  if (at < 0 || at >= ALL_DAYS) return null;
  const v = own[CH[ch] * ALL_DAYS + at];
  return v === MISSING || v === undefined ? null : v / SCALE[CH[ch]];
}

export function normalValue(t: DayContext | undefined, ch: keyof typeof NORMAL, c: County, slot = t?.slot ?? 0) {
  if (!t?.normals) return null;
  const ci = t.order.get(c.f);
  if (ci == null) return null;
  const v = t.normals[(NORMAL[ch] * t.counties + ci) * 366 + slot];
  return v === MISSING || v === undefined ? null : v / NORMAL_SCALE[NORMAL[ch]];
}

const GDD_LIMITS: Record<CropKey, [number, number]> = { C: [10, 30], S: [10, 30], G: [10, 38], W: [0, 26], T: [15.6, 35], R: [10, 35] };

/** Sums a daily measure from the start of the crop's season to the context's day. Null outside the season or for winter wheat, whose season starts the year before. */
export function seasonToDate(t: DayContext | undefined, c: County, k: CropKey, measure: 'gdd' | 'hot') {
  if (!t || k === 'W') return null;
  const [from, to] = seasonDays(k, seasonYearOf(t.day, k));
  if (t.day < from) return null;
  const start = t.index - (t.day - from), end = Math.min(t.index, t.index - (t.day - to));
  const [base, cap] = GDD_LIMITS[k];
  let sum = 0, seen = false;
  for (let i = start; i <= end; i++) {
    const hi = dayValue(t, 'tmax', c, i), lo = dayValue(t, 'tmin', c, i);
    if (hi == null || lo == null) continue;
    seen = true;
    sum += measure === 'hot' ? (hi >= 35 ? 1 : 0) : Math.max(0, (Math.min(hi, cap) + Math.max(lo, base)) / 2 - base);
  }
  return seen ? Math.round(sum) : null;
}

// ---------- weekly drought, looked up by day ----------

const WEEK0 = dayOf(2000, 1, 4); // first Drought Monitor map
const B62 = '0123456789abcdefghijklmnopqrstuvwxyz' + 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
/** Per year: the maps of that year for every county, int16 [2][county][week] (worst level, DSCI), and the first week's index. */
const droughtYears = new Map<number, { first: number; weeks: number; data: Int16Array }>();
let droughtOrder: Map<string, number> | null = null;

/** The Drought Monitor maps of one year for every county (the map's drought-this-week layers). */
export function loadDroughtYear(year: number, order: Map<string, number>, weekYears: Record<string, [number, number]>) {
  droughtOrder = order;
  const wy = weekYears[String(year)];
  if (!wy || droughtYears.has(year)) return Promise.resolve();
  const key = `d/${year}`;
  if (!pending.has(key)) {
    pending.set(key, fetchBin(`${DATA_URL}/drought/${year}.bin`).then(a => { droughtYears.set(year, { first: wy[0], weeks: wy[1], data: a }); bump(); }).catch(() => { pending.delete(key); }));
  }
  return pending.get(key)!;
}

/** The Drought Monitor map in effect on a day: worst category (0 none .. 5 D4) and DSCI. */
export function droughtOn(c: County, day: number) {
  const w = Math.floor((day - WEEK0) / 7);
  if (w < 0) return null;
  if (c.wkc) {
    if (2 * w + 1 >= c.wkc.length) return null;
    return { cat: Number(c.wkc[2 * w]), dsci: Math.round((B62.indexOf(c.wkc[2 * w + 1]) / 61) * 500) };
  }
  const y = droughtYears.get(yearOf(day)), ci = droughtOrder?.get(c.f);
  if (!y || ci == null) return null;
  const wi = w - y.first;
  if (wi < 0 || wi >= y.weeks) return null;
  const n = droughtOrder!.size, cat = y.data[ci * y.weeks + wi], dsci = y.data[(n + ci) * y.weeks + wi];
  return cat === MISSING ? null : { cat, dsci };
}
