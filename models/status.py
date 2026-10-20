"""A live panel in the terminal: what is running, how far each job is, and which models have cards.

    python3 models/status.py            # refreshes every 2 s; Ctrl-C to leave
    python3 models/status.py --once

Jobs log to models/outputs/logs/<name>.log (run a model with
`python -m models.<family>.<model>.run 2>&1 | tee models/outputs/logs/<model>.log`); the MODIS pull is read from its
cache folder. No dependencies beyond the standard library.
"""
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OUT = REPO / 'models' / 'outputs'
LOGS = OUT / 'logs'
RAW_MODIS = REPO / 'data' / 'national' / 'raw' / 'modis'
N_COUNTIES = 3109
WATCH = ['pipeline/modis.py', 'models.', 'build_app.py', 'next build', 'wrangler', 'pipeline/']
STEP1 = {'alpha_beta': 'Alpha Beta · yield trend', 'alpha_gamma': 'Alpha Gamma · yield range', 'beta_beta': 'Beta Beta · planted acres', 'beta_gamma': 'Beta Gamma · harvest ratio',
         'gamma_beta': 'Gamma Beta · season temperature', 'gamma_gamma': 'Gamma Gamma · rain distribution', 'epsilon_alpha': 'Epsilon Alpha · freeze dates',
         'delta_beta': 'Delta Beta · drought chance', 'alpha_delta': 'Alpha Delta · yield nowcast', 'alpha_epsilon': 'Alpha Epsilon · loss warning', 'delta_delta': 'Delta Delta · soil moisture fade', 'delta_gamma': 'Delta Gamma · drought path', 'epsilon_beta': 'Epsilon Beta · frost risk by date', 'theta_alpha': 'Theta Alpha · farm yield', 'theta_beta': 'Theta Beta · trust slider', 'zeta_beta': 'Zeta Beta · insurance risk'}
BOLD, DIM, GREEN, YELLOW, RED, END = '\033[1m', '\033[2m', '\033[32m', '\033[33m', '\033[31m', '\033[0m'


def running():
    out = subprocess.run(['ps', '-axo', 'pid=,etime=,command='], capture_output=True, text=True).stdout
    rows = []
    for line in out.splitlines():
        parts = line.split(None, 2)
        if len(parts) < 3:
            continue
        pid, et, cmd = parts
        if any(w in cmd for w in WATCH) and 'status.py' not in cmd and 'grep' not in cmd and '/bin/zsh' not in cmd:
            rows.append((pid, et, re.sub(r'^.*?(python[\d.]* |node )', '', cmd)[:90]))
    return rows


def last_lines(path: Path, n=4):
    try:
        text = path.read_text(errors='replace').replace('\r', '\n')
    except OSError:
        return []
    lines = [l for l in text.splitlines() if l.strip() and 'Warning' not in l and not l.startswith('  ')]
    return lines[-n:]


def fold_progress(path: Path):
    """For a model log: folds seen so far, from lines like '4w 2016:' or 'corn h=1'."""
    try:
        text = path.read_text(errors='replace')
    except OSError:
        return None
    folds = len(re.findall(r'^\S+ (?:\d{4}|h=\d):', text, re.M))
    done = 'card →' in text
    return folds, done


def modis():
    if not RAW_MODIS.exists():
        return 0, 0
    files = list(RAW_MODIS.glob('*.json'))
    newest = max((f.stat().st_mtime for f in files), default=0)
    return len(files), newest


def panel():
    lines = [f"{BOLD}Agrigine jobs{END}  {DIM}{datetime.now():%H:%M:%S}  (Ctrl-C to leave){END}", '']
    procs = running()
    lines.append(f"{BOLD}Running{END}")
    if procs:
        for pid, et, cmd in procs:
            lines.append(f"  {GREEN}●{END} {et:>10}  {cmd}")
    else:
        lines.append(f"  {DIM}nothing{END}")
    lines.append('')
    n, newest = modis()
    age = (time.time() - newest) / 60 if newest else None
    state = f"{GREEN}pulling{END}" if age is not None and age < 10 else f"{YELLOW}idle{END}"
    bar = '#' * int(40 * n / N_COUNTIES) + '.' * (40 - int(40 * n / N_COUNTIES))
    lines.append(f"{BOLD}MODIS pull{END}  [{bar}] {n:,}/{N_COUNTIES:,} counties  {state}" + (f"  {DIM}last file {age:.0f} min ago{END}" if age is not None else ''))
    lines.append('')
    lines.append(f"{BOLD}Model logs{END}  {DIM}{LOGS.relative_to(REPO)}/{END}")
    logs = sorted(LOGS.glob('*.log'), key=lambda p: p.stat().st_mtime, reverse=True) if LOGS.exists() else []
    if not logs:
        lines.append(f"  {DIM}none yet: run a model with  python -m models.<family>.<model>.run 2>&1 | tee models/outputs/logs/<model>.log{END}")
    for p in logs[:4]:
        fp = fold_progress(p); age = (time.time() - p.stat().st_mtime) / 60
        tag = f"{GREEN}done{END}" if fp and fp[1] else (f"{GREEN}live{END}" if age < 3 else f"{YELLOW}quiet {age:.0f} min{END}")
        lines.append(f"  {BOLD}{p.stem}{END}  {tag}" + (f"  {fp[0]} folds so far" if fp and not fp[1] else ''))
        for l in last_lines(p, 3):
            lines.append(f"    {DIM}{l[:110]}{END}")
    lines.append('')
    lines.append(f"{BOLD}Model cards{END}  {DIM}(models/outputs/<model>/card.json){END}")
    for slug, name in STEP1.items():
        card = OUT / slug / 'card.json'
        if card.exists():
            c = json.loads(card.read_text()); ran = c.get('run_at', '')[:16].replace('T', ' ')
            served = sum(1 for byh in c['scores'].values() for s in byh.values() if s.get('decision') == 'model'); total = sum(len(byh) for byh in c['scores'].values())
            lines.append(f"  {GREEN}✓{END} {name:36s} {DIM}run {ran}{END}  serves {served}/{total} targets")
        else:
            lines.append(f"  {DIM}○ {name:36s} not run{END}")
    return '\n'.join(lines)


def main():
    once = '--once' in sys.argv
    try:
        while True:
            text = panel()
            if once:
                print(text); return
            os.system('clear' if os.name != 'nt' else 'cls')
            print(text)
            time.sleep(2)
    except KeyboardInterrupt:
        print()


if __name__ == '__main__':
    main()
