'use client';
// Loads the static data the explorer needs. There is no backend: everything is a file in public/data, written by
// pipeline/build_app.py for every county in the country. Because one bundle can't hold 3,100 counties, the data
// is split by what a screen needs at once:
//   index.json         every county's name, place, soil and crops; cities; the layout of the other files
//   geo.json           county outlines
//   season/common.bin  county-wide season fields (greenness, freeze dates, monthly weather)
//   season/<crop>.bin  one crop's season fields for every county, decoded into County.d[k] on demand (loadCrop)
//   county/<fips>.json one county's storm reports, insurance rows and weekly drought (loadCountyDetail)
// Outlines of the world and the states come from the world-atlas and us-atlas packages.
import type { FeatureCollection, MultiLineString } from 'geojson';
import { useEffect, useState, useSyncExternalStore } from 'react';
import { feature, mesh } from 'topojson-client';
import type { GeometryCollection, Topology } from 'topojson-specification';
import { STATES, STATE_BY_FIPS, STATE_CODES, STATE_VIEW } from './constants';
import type { Bundle, City, County, CropKey, LngLat, Num, StateCode } from './types';

export interface Outlines {
  land: FeatureCollection;
  worldLines: MultiLineString;
  usStates: FeatureCollection;
  stateLines: MultiLineString;
}
type World = Topology<{ countries: GeometryCollection; land: GeometryCollection }>;
type Usa = Topology<{ states: GeometryCollection<{ name: string }>; nation: GeometryCollection }>;

export const DATA_URL = '/data';
const MISSING = -32768;

interface IndexCounty { f: string; n: string; s: StateCode; c: LngLat; aws: Num; dr: Num; nc: Partial<Record<CropKey, Num>>; crops: CropKey[] }
export interface DataIndex {
  /** 2000–2025, plus 2026–2028 when the build carries predictions (status letter p). */
  years: number[];
  observedThrough?: number;
  /** Years past the records with daily files (storage channels faded from the last recorded day, the rest the normal). */
  dailyPredicted?: number[];
  weekStart: string;
  nWeeks: number;
  /** Per calendar year: [first week index, weeks] in the drought files. */
  weekYears: Record<string, [number, number]>;
  daily: { channels: string[]; scale: number[]; missing: number; normals: string[]; normalScale: number[] };
  season: { crop: [string, number][]; common: [string, number][]; crops: CropKey[]; lossGroups: string[] };
  states: Record<StateCode, string>;
  /** Per state: the share (0-100) of its counties in severe drought, per Drought Monitor week. */
  droughtShare?: Record<StateCode, number[]>;
  counties: IndexCounty[];
  cities: City[];
}

let index: DataIndex | null = null;
export const dataIndex = () => index;

const fetchJson = <T,>(url: string) => fetch(url).then(res => {
  if (!res.ok) throw new Error(`${url} returned ${res.status}`);
  return res.json() as Promise<T>;
});
const fetchBin = (url: string) => fetch(url).then(res => {
  if (!res.ok) throw new Error(`${url} returned ${res.status}`);
  return res.arrayBuffer();
}).then(b => new Int16Array(b));

/** Decodes a [field][county][year] int16 file into per-county arrays, by field name. */
function fields(data: Int16Array, layout: [string, number][], counties: number, years: number) {
  const out = new Map<string, (j: number) => Num[]>();
  layout.forEach(([name, scale], f) => {
    out.set(name, j => {
      const base = (f * counties + j) * years, arr: Num[] = new Array(years);
      for (let y = 0; y < years; y++) { const v = data[base + y]; arr[y] = v === MISSING ? null : v / scale; }
      return arr;
    });
  });
  return out;
}

/** Fills the state lists in lib/constants from the index, and frames each state from its counties. */
function fillStates(ix: DataIndex) {
  for (const code of Object.keys(ix.states)) { STATES[code] = ix.states[code]; if (!STATE_CODES.includes(code)) STATE_CODES.push(code); }
  const box: Record<string, [number, number, number, number]> = {};
  for (const c of ix.counties) {
    STATE_BY_FIPS[c.f.slice(0, 2)] = c.s;
    const b = (box[c.s] ??= [c.c[0], c.c[0], c.c[1], c.c[1]]);
    b[0] = Math.min(b[0], c.c[0]); b[1] = Math.max(b[1], c.c[0]); b[2] = Math.min(b[2], c.c[1]); b[3] = Math.max(b[3], c.c[1]);
  }
  for (const [code, [x0, x1, y0, y1]] of Object.entries(box)) {
    const span = Math.max(x1 - x0, (y1 - y0) * 1.6, 1);
    STATE_VIEW[code] = [(x0 + x1) / 2, (y0 + y1) / 2, Math.min(7.5, Math.max(4.4, Math.log2(360 / span) - 0.6))];
  }
}

let bundlePromise: Promise<Bundle> | null = null;
let bundle: Bundle | null = null;
let version = 0;
const listeners = new Set<() => void>();
const bump = () => { version++; listeners.forEach(l => l()); };

/** The counties with their outlines, soil and county-wide seasons; crops are decoded on demand with loadCrop. */
export function loadBundle(): Promise<Bundle> {
  bundlePromise ??= Promise.all([fetchJson<DataIndex>(`${DATA_URL}/index.json`), fetchJson<[string, LngLat[][]][]>(`${DATA_URL}/geo.json`), fetchBin(`${DATA_URL}/season/common.bin`)])
    .then(([ix, geo, common]) => {
      index = ix;
      fillStates(ix);
      const rings = new Map(geo);
      const ny = ix.years.length, get = fields(common, ix.season.common, ix.counties.length, ny);
      const counties: County[] = ix.counties.map((c, j) => {
        const mp: Num[] = [], mx: Num[] = [];
        for (let y = 0; y < ny; y++) for (let m = 1; m <= 12; m++) { mp.push(get.get(`mp${m}`)!(j)[y]); mx.push(get.get(`mx${m}`)!(j)[y]); }
        const nm = get.get('nm')!(j);
        return {
          f: c.f, n: c.n, s: c.s, p: rings.get(c.f) ?? [], c: c.c, aws: c.aws, dr: c.dr, nc: c.nc, crops: c.crops, d: {},
          md: nm.some(v => v != null) ? { nm, nx: get.get('nx')!(j), em: get.get('em')!(j), na: get.get('na')!(j), pk: get.get('pk')!(j) } : null,
          mp, mx, fz: { ls: get.get('ls')!(j), ff: get.get('ff')!(j), sr: get.get('sr')!(j), sp: get.get('sp')?.(j), fd: get.get('fd')?.(j) },
        };
      });
      bundle = { years: ix.years, cities: ix.cities, weekStart: ix.weekStart, nWeeks: ix.nWeeks, states: ix.states, counties, cropsLoaded: [] };
      return bundle;
    })
    .catch(e => { bundlePromise = null; throw e; });
  return bundlePromise;
}

const cropPending = new Map<CropKey, Promise<void>>();
const CROP_INDEX: Record<CropKey, number> = { C: 0, S: 1, W: 2, G: 3, T: 4, R: 5 };

/** Decodes one crop's season file into every county that grows it. Resolves at once when already loaded. */
export function loadCrop(k: CropKey): Promise<void> {
  if (bundle?.cropsLoaded.includes(k)) return Promise.resolve();
  if (!cropPending.has(k)) {
    cropPending.set(k, Promise.all([loadBundle(), fetchBin(`${DATA_URL}/season/${k}.bin`), fetch(`${DATA_URL}/season/${k}.status`).then(r => r.text())])
      .then(([b, data, status]) => {
        const ix = index!, ny = ix.years.length, get = fields(data, ix.season.crop, b.counties.length, ny);
        const groups = ix.season.lossGroups.length;
        b.counties.forEach((c, j) => {
          if (!c.crops.includes(k)) return;
          const f = (name: string) => get.get(name)!(j);
          c.d[k] = { y: f('y'), a: f('a'), st: status.slice(j * ny, (j + 1) * ny), ap: f('ap'), ah: f('ah'), pd: f('pd'), pr: f('pr'), pa: f('pa'), tv: f('tv'), ht: f('ht'), gd: f('gd'), sv: f('sv'), wk: f('wk'), ds: f('ds') };
          const sh = f('sh');
          if (sh.some(v => v != null)) (c.ir ??= {})[k] = { sh, yi: f('yi'), yn: f('yn') };
          (c.sw ??= {})[k] = { hn: f('hn'), fh: f('fh'), dry: f('dry'), hr: f('hr') };
          if (get.has('yl')) { const yl = f('yl'); if (yl.some(v => v != null)) (c.rg ??= {})[k] = { yl, yh: f('yh'), rl: f('rl'), rh: f('rh'), pl: get.has('pl') ? f('pl') : undefined, ph: get.has('ph') ? f('ph') : undefined }; }
          const st = [f('s0'), f('s1'), f('s2'), f('s3'), f('s4'), f('sd')];
          (c.sm ??= {})[k] = ix.years.map((_, y) => st.map(a => a[y] ?? 0));
          // Insurance rows in the same shape the per-county detail uses, so lib/insurance.ts reads either.
          const ins = c.ins ?? (c.ins = []);
          for (let g = 0; g < groups; g++) {
            const usd = f(`i${g}`);
            for (let y = 0; y < ny; y++) if (usd[y]) ins.push([y, CROP_INDEX[k], g, Math.round(usd[y]! * 1000)]);
          }
        });
        b.cropsLoaded.push(k);
        bump();
      })
      .catch(e => { cropPending.delete(k); throw e; }));
  }
  return cropPending.get(k)!;
}

interface Detail { f: string; wkc?: string | null; ev?: County['ev']; ins?: County['ins']; insm?: County['insm'] }
const detailPending = new Map<string, Promise<void>>();

/** Fetches a county's storm reports, insurance rows and weekly drought into its record. */
export function loadCountyDetail(c: County): Promise<void> {
  if (c.detail) return Promise.resolve();
  if (!detailPending.has(c.f)) {
    detailPending.set(c.f, fetchJson<Detail>(`${DATA_URL}/county/${c.f}.json`).then(d => {
      c.wkc = d.wkc ?? null; c.ev = d.ev ?? []; c.insm = d.insm ?? [];
      if (d.ins) c.ins = d.ins;         // the detail has every crop's rows, by season and cause
      c.detail = true;
      bump();
    }).catch(e => { detailPending.delete(c.f); throw e; }));
  }
  return detailPending.get(c.f)!;
}

const subscribe = (l: () => void) => { listeners.add(l); return () => { listeners.delete(l); }; };
/** Re-renders when a crop file or a county's detail arrives. Returns a counter to put in dependency lists. */
export function useDataVersion() {
  return useSyncExternalStore(subscribe, () => version, () => 0);
}

/** Loads a crop's seasons and re-renders when they arrive. */
export function useCrop(k: CropKey) {
  const v = useDataVersion();
  useEffect(() => { loadCrop(k).catch(() => undefined); }, [k]);
  return v;
}

/** Loads a county's detail (storm reports, insurance by month, weekly drought) and re-renders when it arrives. */
export function useCountyDetail(c: County | null | undefined) {
  const v = useDataVersion();
  useEffect(() => { if (c) loadCountyDetail(c).catch(() => undefined); }, [c]);
  return v;
}

async function loadOutlines(): Promise<Outlines> {
  const [w, u] = await Promise.all([import('world-atlas/countries-110m.json'), import('us-atlas/states-10m.json')]);
  const world = w.default as unknown as World;
  const usa = u.default as unknown as Usa;
  return {
    land: feature(world, world.objects.land) as unknown as FeatureCollection,
    worldLines: mesh(world, world.objects.countries),
    usStates: feature(usa, usa.objects.states) as unknown as FeatureCollection,
    stateLines: mesh(usa, usa.objects.states, (a, b) => a !== b),
  };
}

export function useAgData() {
  const [data, setData] = useState<Bundle | null>(null);
  const [outlines, setOutlines] = useState<Outlines | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    loadBundle().then(b => live && setData(b), e => live && setError(String(e.message || e)));
    // Outlines are optional: without them the counties still draw.
    loadOutlines().then(o => live && setOutlines(o), () => undefined);
    return () => {
      live = false;
    };
  }, []);
  return { bundle: data, outlines, error };
}
