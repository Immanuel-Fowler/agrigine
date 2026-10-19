'use client';
// Which model serves what. predict/index.json (models/common/outputs.py) lists every model card from
// models/outputs/registry.json with its backtest scores and the serving decision per target and horizon. The predicted
// seasons themselves travel in the season files (status letter p, with the yield and rain ranges); the day-by-day
// prediction channels (drought chance, the in-season yield nowcast, frost risk by date) come back with the later
// steps of models/PLAN.md and read null until then.
import { useEffect, useState } from 'react';
import { FIRST_YEAR, LAST_OBSERVED_YEAR, seasonYearOf, type DayContext } from './daily';
import type { County, CropKey } from './types';

export interface ModelTarget {
  t: string; h: string; n: number | null;
  skill: number | null; serves: 'model' | 'baseline' | null;
  err: number | null; base: number | null; unit: string | null; coverage: number | null;
}
export interface ModelCard {
  code: string; id: string; name: string; family: string; kind: string; algorithm: string;
  target: string; horizon: string; baseline: string; test: string; run: string | null; targets: ModelTarget[];
}
export interface PredictIndex { years: number[]; observedThrough: number; builtAt: string; models: ModelCard[] }
export interface PredictData { index: PredictIndex | null; missing: boolean }

/** The crop's name in the model cards' target column. */
export const TARGET_CROP: Record<CropKey, string> = { C: 'corn', S: 'soybeans', W: 'wheat', G: 'sorghum', T: 'cotton', R: 'rice' };

let index: PredictIndex | null = null;
let missing = false;
let shared: Promise<void> | null = null;

function loadShared() {
  shared ??= fetch('/data/predict/index.json')
    .then(r => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
    .then(j => { index = j; })
    .catch(() => { missing = true; });
  return shared;
}

/** The model cards (null while they load; `missing` when this build has no predictions). */
export function usePredict(): PredictData {
  const [, rerender] = useState(0);
  useEffect(() => {
    let live = true;
    loadShared().then(() => live && rerender(n => n + 1));
    return () => { live = false; };
  }, []);
  return { index, missing };
}

export const modelCard = (ix: PredictIndex | null | undefined, code: string) => ix?.models.find(m => m.code === code) ?? null;

/** One model's score for a target (a crop, or a crop:field) at a horizon in seasons. */
export function scoreOf(ix: PredictIndex | null | undefined, code: string, target: string, h: number | string = 1): ModelTarget | null {
  return modelCard(ix, code)?.targets.find(x => x.t === target && x.h === String(h)) ?? null;
}

/** Day-by-day prediction channels (drought_4w, drought_8w, yield_<crop>): not published yet, so null. */
// eslint-disable-next-line @typescript-eslint/no-unused-vars
export function predicted(t: DayContext | undefined, channel: string, c: County): number | null {
  return null;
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

/** The expected yield of the predicted season this day belongs to (2026–2028): Alpha Beta's trend with Alpha Gamma's range. */
export function expectedYield(t: DayContext | undefined, k: CropKey, c: County, seasonDays: (k: CropKey, y: number) => [number, number]): ExpectedYield | null {
  if (!t) return null;
  const season = seasonYearOf(t.day, k), i = season - FIRST_YEAR, d = c.d[k];
  if (season <= LAST_OBSERVED_YEAR || !d || d.st[i] !== 'p' || d.y[i] == null) return null;
  const y = d.y[i]!, rg = c.rg?.[k], lo = rg?.yl[i], hi = rg?.yh[i];
  const [from, to] = seasonDays(k, season);
  return { pct: d.a[i] ?? 0, bu: y, lo: lo == null ? null : y * (1 + lo / 100), hi: hi == null ? null : y * (1 + hi / 100),
    season, phase: t.day < from ? 'before' : t.day > to ? 'after' : 'during', predicted: true };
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
