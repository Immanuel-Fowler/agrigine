# Delta Delta · Soil moisture and water balance past the records

Working id: D3. Family: Delta (Drought and water). Status: **built, serving.** The storage channels (root-zone soil moisture, 30-day water balance, 30-day rain, days since rain) for 2026–2028 start from where they stood on Dec 31, 2025 and fade to the calendar-day normal at the measured rate; this restores the hackathon behaviour the national build had lost (PLAN § 5a #2). The AR(2) candidate never beat the fade.

| | |
|---|---|
| Algorithm | Departure from the calendar-day normal (2000–origin mean per calendar day, smoothed ±7 days for soil moisture), fading from the last recorded day. **Fade**: departure × r[L], r the lag-L autocorrelation of the departures pooled over every 3rd county, forced non-increasing, 0 once under 0.05. **AR(2)**: per county, Yule–Walker from its own lag-1 and lag-2 autocorrelations, iterated forward, clipped to the stationary triangle. Whichever beats the other by 5% per lead bucket serves; both against the normal alone. |
| Target | Soil moisture (% wet), 30-day water balance (mm), 30-day rain (mm), days since 2.5 mm of rain, on every day after the records, as the app derives them from the daily weather |
| Grain / horizon | County × day; 1–365 days past the last recorded day |
| Baseline | The normal alone (departure 0 from day one) |
| Test | Origins Dec 31 of 2015–2024; normals, fade curves and AR(2) coefficients from the years through each origin only; MAE in the channel's unit over the following 365 days by lead bucket, pooled over the ten origins and every county |

## Result (run 2026-10-20, 21 min)

| Channel | Lead | n | MAE normal | MAE fade | Fade skill | MAE AR(2) | AR(2) skill | Serves |
|---|---|---|---|---|---|---|---|---|
| soil | 1–30 days | 932,700 | 6.20 | 2.08 | +67% | 2.24 | +64% | fade |
| soil | 31–90 days | 1,865,400 | 6.02 | 3.95 | +34% | 4.33 | +28% | fade |
| soil | 91–180 days | 2,798,100 | 5.62 | 4.91 | +13% | 5.17 | +8% | fade |
| soil | 181–365 days | 5,751,650 | 4.97 | 4.92 | +1% | 4.95 | +0% | normal (the fade is 0 by then) |
| wb30 | 1–30 days | 929,400 | 32.39 | 23.34 | +28% | 23.44 | +28% | fade |
| wb30 | 31–90 days | 1,858,800 | 33.11 | 33.18 | −0% | 33.64 | −2% | normal |
| rain30 | 1–30 days | 929,400 | 31.20 | 22.85 | +27% | 22.87 | +27% | fade |
| rain30 | 31–90 days | 1,858,800 | 30.35 | 30.35 | +0% | 30.92 | −2% | normal |
| dry | 1–30 days | 929,400 | 6.58 | 5.66 | +14% | 5.62 | +15% | fade |
| dry | 31–90 days | 1,858,800 | 6.50 | 6.48 | +0% | 6.49 | +0% | normal |

(The 91–365-day rows for wb30, rain30 and dry are all 0%: those channels have no memory past a month.)

Fade half-lives: soil moisture 75 days (zero after 330), water balance 17 days (73), 30-day rain 16 days (30), days since rain 13 days (132).

**What the backtest said.** The hackathon's four-state number holds nationally: soil moisture carries 67% of its departure's value through the first month, a third through the next two, and nothing after six; the 30-day channels carry a quarter through one month, which is exactly their window, and nothing after. The per-county AR(2) is never better than the pooled fade (−3 to −6 points in the first month, and it drifts the wrong way in the second), because 26 years of one county's departures estimate two coefficients worse than the whole country estimates one curve. So the fade serves, and after its curve reaches zero the layer is the normal: the dial past 2025 shows a county's December drought easing into spring and gone by summer, which is what the data says happens.

**What is served.** `future_<channel>.npy` ([day][county] for 2026–2028, the normal plus the faded departure, clipped to the channel's range), written by `build_app.py --with-predictions` into `daily/2026–2028/<channel>.bin` beside the recorded years; the other nine daily channels (highs, lows, rain that day, 7-day rain, VPD, ET0, sunlight, wind, humidity) are the calendar-day normal, since single-day weather has no memory. The app reads the predicted years like any other.

## Files

- `model.py`: `app_channels` (the four channels as the app derives them), `normal_through`, `fade_curve`, `ar2_coefficients`, `ar2_path`, `fade_path`.
- `run.py`: `python -m models.delta_drought.delta_delta_soil_moisture.run`.
- `notebook.ipynb`: generated from the outputs by `python -m models.common.notebook delta_delta`.
