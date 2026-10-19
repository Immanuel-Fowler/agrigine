import type { CropKey, StateCode } from './types';

/** State names, filled from the data index when the bundle loads (lib/data.ts); national, so not hard-coded. */
export const STATES: Record<StateCode, string> = {};
export const STATE_CODES: StateCode[] = [];
export const STATE_BY_FIPS: Record<string, StateCode> = {};
/** Longitude, latitude and zoom that frame each state, computed from its counties when the bundle loads. */
export const STATE_VIEW: Record<StateCode, [number, number, number]> = {};

export const CROPS: CropKey[] = ['C', 'S', 'W', 'G', 'T', 'R'];
export const CROP_NAME: Record<CropKey, string> = { C: 'corn', S: 'soybeans', W: 'winter wheat', G: 'sorghum', T: 'cotton', R: 'rice' };
export const CROP_TITLE: Record<CropKey, string> = { C: 'Corn', S: 'Soybeans', W: 'Winter wheat', G: 'Sorghum', T: 'Cotton', R: 'Rice' };
/** Yield units: bushels per acre except cotton and rice, which NASS reports in pounds per acre. */
export const YIELD_UNIT: Record<CropKey, string> = { C: 'bu/ac', S: 'bu/ac', W: 'bu/ac', G: 'bu/ac', T: 'lb/ac', R: 'lb/ac' };
export const SEASON_LABEL: Record<CropKey, string> = { C: 'May–Sep', S: 'May–Oct', W: 'Sep–Jun', G: 'Jun–Oct', T: 'Apr–Oct', R: 'Apr–Sep' };
/** Calendar months of each crop's growing season that fall in the harvest year (winter wheat starts the September before). */
export const SEASON_MONTHS: Record<CropKey, number[]> = {
  C: [5, 6, 7, 8, 9],
  S: [5, 6, 7, 8, 9, 10],
  W: [1, 2, 3, 4, 5, 6],
  G: [6, 7, 8, 9, 10],
  T: [4, 5, 6, 7, 8, 9, 10],
  R: [4, 5, 6, 7, 8, 9],
};
export const MAX_WEEKS: Record<CropKey, number> = { C: 22, S: 27, W: 44, G: 22, T: 29, R: 26 };

export const MONTH_LETTER = ['J', 'F', 'M', 'A', 'M', 'J', 'J', 'A', 'S', 'O', 'N', 'D'];
export const MONTH_SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** A season counts as a severe-drought season at 4+ weeks in D2 or worse; below that, yields barely move in this data. */
export const SEVERE_WEEKS = 4;
