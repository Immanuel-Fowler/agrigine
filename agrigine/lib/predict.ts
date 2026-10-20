'use client';
// Which model serves what. predict/index.json (models/common/outputs.py) lists every model card from
// models/outputs/registry.json with its backtest scores and the serving decision per target and horizon. The predicted
// seasons themselves travel in the season files (status letter p, with the yield and rain ranges); the day-by-day
// prediction channels (drought chance, the in-season yield nowcast, frost risk by date) come back with the later
// steps of models/PLAN.md and read null until then.
import { useEffect, useState } from 'react';
import { FIRST_YEAR, LAST_OBSERVED_YEAR, LAST_YEAR, seasonYearOf, type DayContext } from './daily';
import type { County, CropKey } from './types';

export interface ModelTarget {
  t: string; h: string; n: number | null;
  skill: number | null; serves: 'model' | 'baseline' | null;
  err: number | null; base: number | null; unit: string | null; coverage: number | null;
  /** Probability models: ranking quality, and the drought list's for comparison. */
  auc?: number | null; auc_drought?: number | null; catch_model?: number | null; catch_drought?: number | null;
}
export interface ModelCard {
  code: string; id: string; name: string; family: string; kind: string; algorithm: string;
  target: string; horizon: string; baseline: string; test: string; run: string | null; targets: ModelTarget[];
  /** Where the build departs from models/PLAN.md. */
  deviations?: string[];
}
export interface PredictIndex {
  years: number[]; observedThrough: number; builtAt: string; models: ModelCard[];
  /** The day-by-day prediction channels in predict/<year>.bin ([channel][county][day of year] int16), when a daily model has run. */
  daily?: { channels: string[]; scale: number; missing: number; unit: string };
  /** Calendar channels in predict/static.bin ([channel][county][slot 0–365] int16): frost risk by date. */
  static?: { channels: string[]; scale: number; missing: number; days: number; unit: string };
}
export interface PredictData { index: PredictIndex | null; missing: boolean; year: number | null }

/** The crop's name in the model cards' target column. */
export const TARGET_CROP: Record<CropKey, string> = { C: 'corn', S: 'soybeans', W: 'wheat', G: 'sorghum', T: 'cotton', R: 'rice' };

let index: PredictIndex | null = null;
let missing = false;
let shared: Promise<void> | null = null;
/** Loaded channel files, keyed "year/channel": int16 [county][day of year]. */
const files = new Map<string, Int16Array>();
const pending = new Map<string, Promise<void>>();
const listeners = new Set<() => void>();
const bump = () => listeners.forEach(l => l());

let statics: Int16Array | null = null;

function loadShared() {
  shared ??= fetch('/data/predict/index.json')
    .then(r => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
    .then(j => { index = j; })
    .then(() => (index?.static ? fetch('/data/predict/static.bin').then(r => r.arrayBuffer()).then(b => { statics = new Int16Array(b); }) : undefined))
    .catch(() => { if (!index) missing = true; });
  return shared;
}

function loadChannel(year: number, channel: string) {
  const key = `${year}/${channel}`;
  if (!index?.daily?.channels.includes(channel) || year < FIRST_YEAR || year > LAST_YEAR || files.has(key)) return Promise.resolve();
  if (!pending.has(key)) {
    pending.set(key, fetch(`/data/predict/${year}/${channel}.bin`)
      .then(r => { if (!r.ok) throw new Error(String(r.status)); return r.arrayBuffer(); })
      .then(b => { files.set(key, new Int16Array(b)); bump(); })
      .catch(() => { pending.delete(key); }));
  }
  return pending.get(key)!;
}

/** The prediction channels a layer reads for a crop, so the map loads only those files for the year on the dial. */
export function channelsFor(metricId: string, k: CropKey): string[] {
  switch (metricId) {
    case 'pDrought4': return ['drought_4w'];
    case 'pDrought8': return ['drought_8w'];
    case 'pYield': return [`yield_${k}`];
    case 'pLoss': return [`loss_${k}`];
    default: return [];
  }
}

/** The channels a county profile reads on a date. */
export const profileChannels = (k: CropKey) => ['drought_4w', 'drought_8w', `yield_${k}`, `loss_${k}`];

/** The model cards (null while they load; `missing` when this build has no predictions), with the given channels of the
 * year loaded; re-renders as files arrive. */
export function usePredict(year?: number, channels: readonly string[] = []): PredictData {
  const [, rerender] = useState(0);
  const key = channels.join(',');
  useEffect(() => {
    let live = true;
    const l = () => live && rerender(n => n + 1);
    listeners.add(l);
    loadShared().then(() => { l(); if (year != null) for (const ch of channels) { loadChannel(year, ch); loadChannel(year + 1, ch); } });
    return () => { live = false; listeners.delete(l); };
  }, [year, key]); // eslint-disable-line react-hooks/exhaustive-deps
  return { index, missing, year: year ?? null };
}

export const modelCard = (ix: PredictIndex | null | undefined, code: string) => ix?.models.find(m => m.code === code) ?? null;

/** One model's score for a target (a crop, or a crop:field) at a horizon in seasons. */
export function scoreOf(ix: PredictIndex | null | undefined, code: string, target: string, h: number | string = 1): ModelTarget | null {
  return modelCard(ix, code)?.targets.find(x => x.t === target && x.h === String(h)) ?? null;
}

/** A county's value for a day-by-day prediction channel (drought_4w, yield_C, loss_C…) on the context's day, in percent. */
export function predicted(t: DayContext | undefined, channel: string, c: County): number | null {
  const p = t?.p, d = p?.index?.daily, ci = t?.order.get(c.f);
  if (!t || p?.year == null || !d || ci == null) return null;
  const arr = files.get(`${p.year}/${channel}`);
  if (!arr) { loadChannel(p.year, channel); return null; }
  const v = arr[ci * t.days + t.index];
  return v === undefined || v === d.missing ? null : v / d.scale;
}

export interface ExpectedYield {
  /** % vs the county trend. */
  pct: number;
  /** The expected yield in the crop's unit, with its 8-in-10 range when the season is predicted. */
  bu: number | null; lo: number | null; hi: number | null;
  season: number; phase: 'before' | 'during' | 'after';
  /** Seasons past the records; the in-season nowcast for recorded seasons is a later step. */
  predicted: boolean;
}

/** The expected yield of the season this day belongs to, as known on this day. Recorded seasons (through 2025): Alpha
 * Delta's nowcast for the day (the trend before planting, the final nowcast after harvest), each year from a model that
 * never saw it. Predicted seasons (2026–2028): Alpha Beta's trend with Alpha Gamma's range. */
export function expectedYield(t: DayContext | undefined, k: CropKey, c: County, seasonDays: (k: CropKey, y: number) => [number, number]): ExpectedYield | null {
  if (!t) return null;
  const season = seasonYearOf(t.day, k), i = season - FIRST_YEAR, d = c.d[k];
  if (!d) return null;
  const [from, to] = seasonDays(k, season);
  const phase = t.day < from ? 'before' : t.day > to ? 'after' : 'during';
  if (season > LAST_OBSERVED_YEAR) {
    if (d.st[i] !== 'p' || d.y[i] == null) return null;
    const y = d.y[i]!, rg = c.rg?.[k], lo = rg?.yl[i], hi = rg?.yh[i];
    return { pct: d.a[i] ?? 0, bu: y, lo: lo == null ? null : y * (1 + lo / 100), hi: hi == null ? null : y * (1 + hi / 100), season, phase, predicted: true };
  }
  const pct = predicted(t, `yield_${k}`, c);
  if (pct == null) return null;
  // The trend the nowcast is measured against: the reported yield divided by its anomaly, when the season was reported.
  const trend = d.st[i] === 'r' && d.y[i] != null && d.a[i] != null && d.a[i]! > -100 ? d.y[i]! / (1 + d.a[i]! / 100) : null;
  return { pct, bu: trend == null ? null : trend * (1 + pct / 100), lo: null, hi: null, season, phase, predicted: false };
}

/** The chance (%) that the season this day belongs to ends at least 10% under the county trend, as known on this day (Alpha Epsilon). */
export function lossChance(t: DayContext | undefined, k: CropKey, c: County): number | null {
  if (!t || seasonYearOf(t.day, k) > LAST_OBSERVED_YEAR) return null;
  return predicted(t, `loss_${k}`, c);
}

/** A county's value for a calendar channel (frost_spring, frost_fall) on the context's date, in percent. */
export function calendarValue(t: DayContext | undefined, channel: string, c: County): number | null {
  const st = index?.static, ci = t?.order.get(c.f);
  if (!t || !st || !statics || ci == null) return null;
  const ch = st.channels.indexOf(channel);
  if (ch < 0) return null;
  const v = statics[(ch * t.counties + ci) * st.days + t.slot];
  return v === undefined || v === st.missing ? null : v / st.scale;
}

/** Frost risk for the date (Epsilon Beta): before July, the chance of another freeze later this spring; from July, of a freeze by now. */
export function frostRisk(t: DayContext | undefined, c: County): { pct: number; spring: boolean } | null {
  if (!t) return null;
  const spring = new Date(Date.UTC(2000, 0, 1) + t.day * 864e5).getUTCMonth() < 6;
  const v = calendarValue(t, spring ? 'frost_spring' : 'frost_fall', c);
  return v == null ? null : { pct: v, spring };
}

/** The county's safe planting date and frost-free days for a predicted year (Epsilon Alpha), as days of year. */
export function planting(c: County, year: number): { safe: number; frostFree: number | null } | null {
  const i = year - FIRST_YEAR, safe = c.fz?.sp?.[i];
  return safe == null ? null : { safe, frostFree: c.fz?.fd?.[i] ?? null };
}
