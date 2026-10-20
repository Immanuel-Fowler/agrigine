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
}
export interface PredictIndex {
  years: number[]; observedThrough: number; builtAt: string; models: ModelCard[];
  /** The day-by-day prediction channels in predict/<year>.bin ([channel][county][day of year] int16), when a daily model has run. */
  daily?: { channels: string[]; scale: number; missing: number; unit: string };
}
export interface PredictData { index: PredictIndex | null; missing: boolean; year: Int16Array | null }

/** The crop's name in the model cards' target column. */
export const TARGET_CROP: Record<CropKey, string> = { C: 'corn', S: 'soybeans', W: 'wheat', G: 'sorghum', T: 'cotton', R: 'rice' };

let index: PredictIndex | null = null;
let missing = false;
let shared: Promise<void> | null = null;
const years = new Map<number, Int16Array>();
const pending = new Map<number, Promise<void>>();

function loadYear(year: number) {
  if (!index?.daily || year < FIRST_YEAR || year > LAST_YEAR || years.has(year)) return Promise.resolve();
  if (!pending.has(year)) {
    pending.set(year, fetch(`/data/predict/${year}.bin`)
      .then(r => { if (!r.ok) throw new Error(String(r.status)); return r.arrayBuffer(); })
      .then(b => { years.set(year, new Int16Array(b)); })
      .catch(() => { pending.delete(year); }));
  }
  return pending.get(year)!;
}

function loadShared() {
  shared ??= fetch('/data/predict/index.json')
    .then(r => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
    .then(j => { index = j; })
    .catch(() => { missing = true; });
  return shared;
}

/** The model cards (null while they load; `missing` when this build has no predictions), and the year's daily prediction file. */
export function usePredict(year?: number): PredictData {
  const [, rerender] = useState(0);
  useEffect(() => {
    let live = true;
    const bump = () => live && rerender(n => n + 1);
    loadShared().then(bump).then(() => { if (year != null) { loadYear(year).then(bump); loadYear(year + 1); } });
    return () => { live = false; };
  }, [year]);
  return { index, missing, year: year == null ? null : years.get(year) ?? null };
}

export const modelCard = (ix: PredictIndex | null | undefined, code: string) => ix?.models.find(m => m.code === code) ?? null;

/** One model's score for a target (a crop, or a crop:field) at a horizon in seasons. */
export function scoreOf(ix: PredictIndex | null | undefined, code: string, target: string, h: number | string = 1): ModelTarget | null {
  return modelCard(ix, code)?.targets.find(x => x.t === target && x.h === String(h)) ?? null;
}

/** A county's value for a day-by-day prediction channel (drought_4w, drought_8w) on the context's day, in the channel's unit (%). */
export function predicted(t: DayContext | undefined, channel: string, c: County): number | null {
  const p = t?.p, d = p?.index?.daily, ci = t?.order.get(c.f);
  if (!t || !p?.year || !d || ci == null) return null;
  const ch = d.channels.indexOf(channel);
  if (ch < 0) return null;
  const v = p.year[(ch * t.counties + ci) * t.days + t.index];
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

/** Frost risk by date: the static channel is not published yet, so null. */
// eslint-disable-next-line @typescript-eslint/no-unused-vars
export function frostRisk(t: DayContext | undefined, c: County): { pct: number; spring: boolean } | null {
  return null;
}

/** The county's safe planting date and frost-free days for a predicted year (Epsilon Alpha), as days of year. */
export function planting(c: County, year: number): { safe: number; frostFree: number | null } | null {
  const i = year - FIRST_YEAR, safe = c.fz?.sp?.[i];
  return safe == null ? null : { safe, frostFree: c.fz?.fd?.[i] ?? null };
}
