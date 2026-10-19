"""Runs every national pull in order. Each step skips what it already has, so re-running after a failure or a new
data release only fetches what is missing. Usage: python3 pipeline/pull_all.py [step ...]

Steps, in order (fast ones first): counties, nclimgrid, usdm, nass, soil, rma, storms, cities, power, modis.
power (~1 h) and modis (many hours) are the slow ones; run them on their own if you want to leave them overnight.
"""
import runpy
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEPS = ['counties', 'nclimgrid', 'usdm', 'nass', 'soil', 'rma', 'storms', 'cities', 'power', 'modis']

for step in sys.argv[1:] or STEPS:
    if step not in STEPS:
        sys.exit(f'unknown step {step}; choose from {", ".join(STEPS)}')
    t0 = time.time()
    print(f'\n===== {step} =====', flush=True)
    sys.path.insert(0, str(HERE))
    runpy.run_path(str(HERE / f'{step}.py'), run_name='__main__')
    print(f'===== {step} done in {(time.time() - t0) / 60:.1f} min =====', flush=True)
