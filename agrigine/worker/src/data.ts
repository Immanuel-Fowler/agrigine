// Reads Agrigine's public data files from the Pages site. Cloudflare's edge caches each file, and parsed JSON stays
// in memory for as long as this Worker instance lives, so most requests read nothing over the network.

export interface Env {
  DATA_BASE_URL: string;
  /** Supabase project URL and publishable key: the account functions take a personal key and check it in the database. */
  SUPABASE_URL: string;
  SUPABASE_ANON_KEY: string;
}

/** Per-request context: the SHA-256 of the personal key sent as "Authorization: Bearer agk_...", if any. */
export interface Ctx { keyHash: string | null }

/** Calls one of the database's account functions (security definer, keyed by the personal key's hash). */
export async function account<T>(env: Env, ctx: Ctx, fn: string, args: Record<string, unknown> = {}): Promise<T> {
  if (!ctx.keyHash) throw new AccountError('This tool reads a person\'s own Agrigine data. Connect with a personal key from the Profile page: send it as "Authorization: Bearer agk_...".');
  const res = await fetch(`${env.SUPABASE_URL}/rest/v1/rpc/${fn}`, {
    method: 'POST', headers: { 'Content-Type': 'application/json', apikey: env.SUPABASE_ANON_KEY, Authorization: `Bearer ${env.SUPABASE_ANON_KEY}` },
    body: JSON.stringify({ p_hash: ctx.keyHash, ...args }),
  });
  if (!res.ok) {
    const text = await res.text();
    if (res.status === 401 || res.status === 403 || text.includes('unknown key')) throw new AccountError('That personal key is not valid. It may have been revoked; make a new one on the Profile page.');
    if (text.includes('read-only key')) throw new AccountError('This key is read-only. On the Profile page, make a key with "can create reports, templates and share" to use this tool.');
    // Database checks (a bad email, a share too long) come back as plain messages the assistant can act on.
    try { const j = JSON.parse(text) as { message?: string }; if (j.message) throw new AccountError(j.message); } catch (e) { if (e instanceof AccountError) throw e; }
    throw new Error(`account request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}
export class AccountError extends Error {}

export async function sha256Hex(text: string) {
  const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, '0')).join('');
}

export type CropKey = 'C' | 'S' | 'W' | 'G' | 'T' | 'R';

export interface IndexCounty { f: string; n: string; s: string; i: number; c: [number, number]; crops: CropKey[] }
export type City = [string, string, string, number, number, number]; // name, state, county fips, lon, lat, population
export interface Index {
  years: number[];
  weekStart: string;
  /** State code → name, every state in the data. */
  states: Record<string, string>;
  daily: { channels: string[]; scale: number[]; missing: number; days: number; normals: { channels: string[]; scale: number[]; days: number } };
  counties: IndexCounty[];
  cities: City[];
}

export interface CropSeries { y: (number | null)[]; a: (number | null)[]; st: string; ap: (number | null)[]; ah: (number | null)[]; pr: (number | null)[]; pa: (number | null)[]; tv: (number | null)[]; ht: (number | null)[]; gd: (number | null)[]; sv: (number | null)[]; wk: (number | null)[]; ds: (number | null)[] }
export interface County {
  f: string; n: string; s: string; c: [number, number];
  aws: number | null; dr: number | null; nc: Partial<Record<CropKey, number | null>>;
  d: Partial<Record<CropKey, CropSeries>>;
  ir?: Partial<Record<CropKey, { sh: (number | null)[]; yi: (number | null)[]; yn: (number | null)[] }>>;
  md: { nm: (number | null)[]; nx: (number | null)[]; na: (number | null)[]; pk: (number | null)[] } | null;
  wkc?: string;
  sw?: Partial<Record<CropKey, { hn: (number | null)[]; fh: (number | null)[]; dry: (number | null)[]; hr: (number | null)[] }>>;
  fz?: { ls: (number | null)[]; ff: (number | null)[]; sr: (number | null)[] };
  ev?: [number, number, number | null, number][];
  ins?: [number, number, number, number][];
}
export type SeasonRows = Record<string, { n: string; y: (number | null)[]; a: (number | null)[]; st: string; ap: (number | null)[]; sv: (number | null)[]; wk: (number | null)[]; pa: (number | null)[]; ht: (number | null)[]; ins: number[] }>;

const memory = new Map<string, Promise<unknown>>();

async function get(env: Env, path: string, kind: 'json' | 'bytes') {
  const res = await fetch(`${env.DATA_BASE_URL}/data/${path}`, { cf: { cacheTtl: 86400, cacheEverything: true } });
  if (!res.ok) throw new Error(`Data file ${path} returned ${res.status}`);
  return kind === 'json' ? res.json() : res.arrayBuffer();
}

/** A data file, fetched once per Worker instance. Daily files are big, so only the last few are kept. */
function cached<T>(env: Env, path: string, kind: 'json' | 'bytes'): Promise<T> {
  let hit = memory.get(path);
  if (!hit) {
    hit = get(env, path, kind).catch(e => { memory.delete(path); throw e; });
    memory.set(path, hit);
    const daily = [...memory.keys()].filter(k => k.endsWith('.daily.bin'));
    if (daily.length > 3) memory.delete(daily[0]);
  }
  return hit as Promise<T>;
}

export const loadIndex = (env: Env) => cached<Index>(env, 'api/index.json', 'json');
export const loadCounty = (env: Env, fips: string) => cached<County>(env, `api/county/${fips}.json`, 'json');
export const loadSeason = (env: Env, state: string, k: CropKey) => cached<SeasonRows>(env, `api/season/${state}-${k}.json`, 'json');
/** One county's daily weather for every year: int16 [channel][day since 2000-01-01]. */
export const loadCountyDaily = (env: Env, fips: string) => cached<ArrayBuffer>(env, `county/${fips}.daily.bin`, 'bytes');
export const loadNormals = (env: Env) => cached<ArrayBuffer>(env, 'daily/normals.bin', 'bytes');
