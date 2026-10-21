"""Delta Epsilon (D4): backtest next season's drought summary (weeks in D2+, mean DSCI, worst level) against the county's
typical season, rolling origin 2016–2025; the 2026 forecast; card.

    python -m models.delta_drought.delta_epsilon_season_drought.run
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from models.common import data as D, metrics as M, registry as R
from .model import FEATURES, SeasonDrought, table

CODE, WID = 'Delta Epsilon', 'D4'
OUT = D.OUT / 'delta_epsilon'
DEVIATIONS = ["One pooled model across crops (crop as a feature) rather than one per crop window: the drought state at the year's end is county-wide and the windows overlap."]


def main():
    OUT.mkdir(parents=True, exist_ok=True); t0 = time.time()
    t = table(); parts = []
    for Y in D.TEST_YEARS:
        tr = t[t.target_year.le(Y - 1) & t.y_wk.notna()]; te = t[t.target_year.eq(Y) & t.y_wk.notna()].copy()
        m = SeasonDrought().fit(tr); pr = m.predict(te)
        te['p_wk'], te['p_dsci'], te['p_sv'], te['p_d2'] = pr['wk'], pr['dsci'], pr['sv_expected'], pr['p_d2']
        parts.append(te)
        print(f"season   {Y}: train {len(tr):,} test {len(te):,}  weeks MAE {M.mae(te.p_wk, te.y_wk):.2f} vs typical {M.mae(te.typ_wk, te.y_wk):.2f}  DSCI MAE {M.mae(te.p_dsci, te.y_dsci):.1f} vs {M.mae(te.typ_dsci, te.y_dsci):.1f}  level MAE {M.mae(te.p_sv, te.y_sv):.2f} vs {M.mae(te.typ_sv, te.y_sv):.2f}  P(D2+) Brier {M.brier(te.p_d2, te.y_sv >= 3):.3f}  {time.time() - t0:.0f} s", flush=True)
    p = pd.concat(parts, ignore_index=True)
    scores, by_region = {}, {}
    for name, pred, truth, base, unit in (('weeks in D2+', 'p_wk', 'y_wk', 'typ_wk', 'weeks'), ('mean DSCI', 'p_dsci', 'y_dsci', 'typ_dsci', 'DSCI'), ('worst level (expected)', 'p_sv', 'y_sv', 'typ_sv', 'levels 0–5')):
        s = {'n': int(len(p)), 'mae_model': M.mae(p[pred], p[truth]), 'mae_baseline': M.mae(p[base], p[truth]), 'bias_model': M.bias(p[pred], p[truth]), 'unit': unit}
        s['skill'] = M.skill(s['mae_model'], s['mae_baseline']); s['decision'] = M.decide(s['skill']); scores[name] = {'next season': s}
        by_region[name] = {'next season': {r: {'n': int(len(g)), 'skill': M.skill(M.mae(g[pred], g[truth]), M.mae(g[base], g[truth]))} for r, g in p.groupby('region')}}
        print(f"{name:24s} pooled n={s['n']:,}  MAE {s['mae_model']:.3f} vs typical {s['mae_baseline']:.3f}  skill {s['skill']:+.0%}  serves {s['decision']}", flush=True)
    d2 = (p.y_sv >= 3).astype(float); typ_p = (p.typ_sv >= 3).astype(float) * 0 + p.groupby(['fips', 'crop']).y_sv.transform(lambda s: np.nan).fillna(0) + float(d2.mean())
    s = {'n': int(len(p)), 'positive_rate': float(d2.mean()), 'brier_model': M.brier(p.p_d2, d2), 'brier_baseline': M.brier(typ_p, d2), 'auc': M.auc(p.p_d2, d2), 'unit': 'Brier'}
    s['skill'] = M.skill(s['brier_model'], s['brier_baseline']); s['decision'] = M.decide(s['skill']); scores['severe drought (D2+) next season'] = {'next season': s}
    print(f"P(D2+) next season: Brier {s['brier_model']:.4f} vs base rate {s['brier_baseline']:.4f} (skill {s['skill']:+.0%}) AUC {s['auc']:.3f}", flush=True)
    p.sample(min(len(p), 500_000), random_state=0).to_parquet(OUT / 'backtest.parquet', index=False)
    # 2026 from the end of 2025.
    m = SeasonDrought().fit(t[t.y_wk.notna()]); at = t[t.year.eq(D.LAST_YEAR)].copy(); pr = m.predict(at)
    fc = pd.DataFrame({'fips': at.fips.to_numpy(), 'crop': at.crop.to_numpy(), 'year': D.LAST_YEAR + 1, 'weeks_model': pr['wk'], 'weeks_typical': at.typ_wk.to_numpy(), 'dsci_model': pr['dsci'], 'dsci_typical': at.typ_dsci.to_numpy(),
                       'level_model': np.round(pr['sv_expected']), 'level_typical': at.typ_sv_mode.to_numpy(), 'p_d2': pr['p_d2'],
                       'served_weeks': scores['weeks in D2+']['next season']['decision'], 'served_dsci': scores['mean DSCI']['next season']['decision'], 'served_level': scores['worst level (expected)']['next season']['decision']})
    fc.to_parquet(OUT / 'forecast.parquet', index=False)
    (OUT / 'scores.json').write_text(json.dumps({'scores': scores, 'by_region': by_region}, indent=1))
    R.save(R.Card(code=CODE, working_id=WID, family='Delta · Drought and water', name='Season drought summary, one season out', kind='ml',
        algorithm='LightGBM: Poisson for weeks in D2+, L2 for the mean DSCI, stacked binaries P(level ≥ j) made monotone for the worst level (expected level = Σ P(≥ j)); one pooled model across crop windows',
        target='Next season\'s weeks in D2+, mean DSCI and worst Drought Monitor level for the county and crop window', grain='County × crop × season', horizon='1 season (2026)',
        features=FEATURES, method='Features at the year\'s end: the ending season\'s summary and the county\'s typical season through it, the DSCI on the last map of the year, Dec 31 soil moisture and its county mean, soil, crop, region. Rolling origin 2016–2025.',
        baseline='The county\'s typical season through the origin (expanding mean weeks and DSCI; expected level) and, for P(D2+), the pooled base rate.', test='MAE per target and Brier/AUC for P(D2+), pooled over 2016–2025.',
        scores=scores, by_region=by_region, outputs=[str(OUT / 'forecast.parquet')], notes=[f'{len(fc):,} county × crop forecasts for 2026; 2027–2028 stay the typical season (one season out only).'], deviations=DEVIATIONS, seconds=time.time() - t0))
    print(f'card → {OUT / "card.json"}; {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
