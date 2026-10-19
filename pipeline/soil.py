"""Soil for every county: plant-available water in the top 100 cm, the drought-prone share, and NCCPI crop
productivity (corn, soybeans, small grains, cotton), area-weighted over the county's SSURGO map units.

Source: USDA NRCS Soil Data Access (SDA), public SQL endpoint, no account. Same definitions as the hackathon's
starter (muaggatt.aws0100wta × 10; droughty = aws0100wta ≤ 15.2 cm; NCCPI from cointerp, component-weighted).
One query per state for map-unit areas and water, one for NCCPI.
Writes data/national/soil/soil_county.parquet: fips, aws_100cm_mm, droughty_pct, nccpi_corn, nccpi_soy, nccpi_sg, nccpi_cotton.
"""
import pandas as pd

from common import NAT, counties, log, save_failures, session, write

SDA = 'https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest'
OUT = NAT / 'soil'
NCCPI = {
    'nccpi_corn': 'NCCPI - NCCPI Corn Submodel (I)', 'nccpi_soy': 'NCCPI - NCCPI Soybeans Submodel (I)',
    'nccpi_sg': 'NCCPI - NCCPI Small Grains Submodel (II)', 'nccpi_cotton': 'NCCPI - NCCPI Cotton Submodel (II)',
}


def sql(query):
    for n in range(4):
        r = session.post(SDA, json={'query': query, 'format': 'JSON+COLUMNNAME'}, timeout=600)
        if r.ok:
            t = r.json().get('Table', [])
            return pd.DataFrame(t[1:], columns=t[0]) if t else pd.DataFrame()
        log(f'SDA {r.status_code}: {r.text[:120]}')
    raise RuntimeError('SDA failed')


def state(code):
    # Map units overlapping each county of the state, with the acres of the overlap and the map unit's water.
    areas = sql(f"""
      SELECT lao.areasymbol AS county, mao.mukey, mao.areaovacres AS acres, mag.aws0100wta AS aws
      FROM laoverlap lao
      JOIN muaoverlap mao ON mao.lareaovkey = lao.lareaovkey
      JOIN muaggatt mag ON mag.mukey = mao.mukey
      WHERE lao.areatypename = 'County or Parish' AND lao.areasymbol LIKE '{code}%'""")
    # The crop submodels are depth-1 rows under the main NCCPI rule (rulename = submodel), weighted by component share.
    nccpi = sql(f"""
      SELECT mu.mukey, ci.rulename AS mrulename, SUM(ci.interphr * co.comppct_r) / NULLIF(SUM(co.comppct_r), 0) AS v
      FROM legend l
      JOIN mapunit mu ON mu.lkey = l.lkey
      JOIN component co ON co.mukey = mu.mukey
      JOIN cointerp ci ON ci.cokey = co.cokey AND ci.ruledepth = 1
        AND ci.mrulename = 'NCCPI - National Commodity Crop Productivity Index (Ver 3.0)'
      WHERE l.areasymbol LIKE '{code}%' AND ci.rulename IN ({', '.join(repr(v) for v in NCCPI.values())})
      GROUP BY mu.mukey, ci.rulename""")
    for c in ('acres', 'aws'):
        areas[c] = pd.to_numeric(areas[c], errors='coerce')
    areas = areas[areas.acres > 0]
    if len(nccpi):
        nccpi['v'] = pd.to_numeric(nccpi.v, errors='coerce')
        piv = nccpi.pivot_table(index='mukey', columns='mrulename', values='v').rename(columns={v: k for k, v in NCCPI.items()})
        areas = areas.merge(piv, left_on='mukey', right_index=True, how='left')
    rows = []
    for county, g in areas.groupby('county'):
        w = g.acres
        row = {'fips': county, 'state': code}
        has = g.aws.notna()
        row['aws_100cm_mm'] = (g.aws[has] * 10 * w[has]).sum() / w[has].sum() if has.any() else None
        row['droughty_pct'] = 100 * w[has & (g.aws <= 15.2)].sum() / w[has].sum() if has.any() else None
        for k in NCCPI:
            if k in g:
                ok = g[k].notna()
                row[k] = (g[k][ok] * w[ok]).sum() / w[ok].sum() if ok.any() else None
        rows.append(row)
    return pd.DataFrame(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    c = counties()
    fips_of = {f'{s}{f[2:]}': f for f, s in zip(c.fips, c.state)}      # SDA names counties like 'IA153'
    parts, failures = [], []
    for code in sorted(c.state.unique()):
        part = OUT / f'_{code}.parquet'
        if part.exists():
            parts.append(pd.read_parquet(part)); continue
        try:
            df = state(code)
            df['fips'] = df.fips.map(fips_of)
            df = df.dropna(subset=['fips'])
            df.to_parquet(part, index=False); parts.append(df)
            log(f'soil {code}: {len(df)} counties')
        except Exception as e:
            failures.append({'state': code, 'error': str(e)[:200]}); log(f'soil {code} failed: {e}')
    df = pd.concat(parts, ignore_index=True)
    cols = ['fips', 'aws_100cm_mm', 'droughty_pct'] + list(NCCPI)
    for k in cols[1:]:
        if k not in df:
            df[k] = None
    write(df[cols].sort_values('fips'), OUT / 'soil_county.parquet')
    save_failures(OUT / 'soil_failures.json', failures)


if __name__ == '__main__':
    main()
