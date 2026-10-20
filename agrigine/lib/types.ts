// Shape of the data the app loads from public/data (written by pipeline/build_app.py). One record per county; the
// season series are decoded from compact binaries, and the heavy per-county detail (storm reports, insurance rows,
// weekly drought) is fetched when a county is opened (lib/data.ts loadCountyDetail).

/** Corn, soybeans, winter wheat, grain sorghum, upland cotton, rice. */
export type CropKey = 'C' | 'S' | 'W' | 'G' | 'T' | 'R';
/** Two-letter postal code; the list comes from the data index. */
export type StateCode = string;
export type Num = number | null;
export type LngLat = [number, number];

/** One crop's seasons, 2000-2025, plus predicted seasons when loaded. `st` holds one status letter per season. */
export interface CropSeries {
  y: Num[]; // yield, bu/ac (cotton lb/ac, rice lb/ac)
  a: Num[]; // yield vs trend, %
  st: string; // r = reported, n = not reported, s = suppressed (planted, no grain harvested), p = predicted
  ap: Num[]; // acres planted
  ah: Num[]; // acres harvested
  pd?: Num[]; // production, in the crop's NASS unit (bu, 480-lb bales, cwt)
  pr: Num[]; // season rainfall, mm
  pa: Num[]; // season rainfall vs normal, %
  tv: Num[]; // season mean temperature, C
  ht: Num[]; // days at 35 C or hotter
  gd: Num[]; // growing degree days
  sv: Num[]; // worst drought level, 0 none .. 5 D4
  wk: Num[]; // weeks in D2 or worse
  ds: Num[]; // mean DSCI
}
export type SeriesField = Exclude<keyof CropSeries, 'st' | 'pd'>;

/** Predicted seasons only: the 8-in-10 yield range (% of the expected yield) and the rain range (mm). */
export interface RangeSeries {
  yl: Num[]; // yield q10, % vs expected
  yh: Num[]; // yield q90
  rl: Num[]; // season rain p10, mm
  rh: Num[]; // season rain p90
  pl?: Num[]; // production q10, in the crop's NASS unit
  ph?: Num[]; // production q90
}

export interface IrrigationSeries {
  sh: Num[]; // irrigated share, 0-1
  yi: Num[]; // irrigated yield
  yn: Num[]; // dryland yield
}

export interface ModisSeries {
  nm: Num[]; // NDVI mean
  nx: Num[]; // NDVI max
  em: Num[]; // EVI mean
  na: Num[]; // NDVI vs normal, %
  pk: Num[]; // peak greenness day of year
}

/** Crop-season weather measures derived from the daily weather. */
export interface SeasonWeather {
  hn: Num[]; // hot nights, low of 22 C or warmer
  fh: Num[]; // days at 32 C or hotter in the flowering month
  dry: Num[]; // longest run of days under 1 mm of rain
  hr: Num[]; // days with 25 mm of rain or more
}

/** Calendar-year freeze dates (day of year) and April-May rain. */
export interface FreezeSeries {
  ls: Num[]; // last spring freeze
  ff: Num[]; // first fall freeze
  sr: Num[]; // spring rain, mm
  sp?: Num[]; // predicted years: safe planting date (day of year after the 9-in-10 last spring freeze)
  fd?: Num[]; // predicted years: frost-free days to the 1-in-10 first fall freeze
}

/** One NOAA storm report: days since 2000-01-01, type code (0 hail, 1 wind, 2 tornado, 3 flood, 4 other), magnitude, crop damage in USD. */
export type StormEvent = [number, number, number | null, number];

export interface County {
  f: string; // 5-digit FIPS, always text
  n: string; // name without "County"
  s: StateCode;
  p: LngLat[][]; // outer rings
  c: LngLat; // centroid
  aws: Num; // soil water storage, mm
  dr: Num; // drought-prone soil, %
  nc: Partial<Record<CropKey, Num>>; // NCCPI per crop
  /** Crops NASS has ever reported for this county; a key in `d` once that crop's season file is loaded. */
  crops: CropKey[];
  d: Partial<Record<CropKey, CropSeries>>;
  ir?: Partial<Record<CropKey, IrrigationSeries>>;
  rg?: Partial<Record<CropKey, RangeSeries>>;
  md: ModisSeries | null;
  mp?: Num[]; // monthly rainfall, 26 years x 12 months
  mx?: Num[]; // monthly mean daily high, 26 years x 12 months
  wkc?: string | null; // weekly drought, 2 characters per week from weekStart (loaded with the county detail)
  sw?: Partial<Record<CropKey, SeasonWeather>>;
  fz?: FreezeSeries;
  /** Storm reports per crop season: [hail, wind, tornado, flood, other, crop damage USD] per year; predicted years hold the 2000–2025 average. */
  sm?: Partial<Record<CropKey, number[][]>>;
  /** Every storm report (loaded with the county detail). */
  ev?: StormEvent[];
  /** Crop insurance payouts by season and cause: [season-year index, crop, cause group, USD]; see lib/insurance.ts */
  ins?: [number, number, number, number][];
  /** Crop insurance payouts by month of loss: [crop, loss-year index, month, USD] (loaded with the county detail) */
  insm?: [number, number, number, number][];
  /** True once ev, insm and wkc have been fetched. */
  detail?: boolean;
}

/** [name, state, county FIPS, longitude, latitude, population] */
export type City = [string, StateCode, string, number, number, number];

export interface Bundle {
  years: number[];
  cities?: City[];
  weekStart: string;
  nWeeks: number;
  /** State code → name, every state in the data. */
  states: Record<StateCode, string>;
  counties: County[];
  /** Which crop season files have been decoded into the counties. */
  cropsLoaded: CropKey[];
}
