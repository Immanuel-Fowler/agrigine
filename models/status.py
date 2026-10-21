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
# How to read a model's progress from its log: (regex for one finished fold, folds expected in a full run).
FOLDS = {
    'alpha_beta': (r'^\w+\s+h=\d', 18), 'alpha_gamma': (r'^\w+\s+h=\d', 18), 'beta_beta': (r'^\w+\s+h=\d', 18), 'beta_gamma': (r'^\w+\s+n=', 6),
    'gamma_beta': (r'^(\w+\s+\w+\s+h=\d|month\s+\d+:)', 84), 'gamma_gamma': (r'^\w+\s+h=\d', 18), 'epsilon_alpha': (r'^(spring|fall)\s+h=\d', 6),
    'delta_beta': (r'^[48]w \d{4}:', 52), 'alpha_delta': (r'^\w+\s+\d{4}:', 156), 'alpha_epsilon': (r'^\w+\s+\d{4}:', 156),
    'delta_delta': (r'^\w+\s+\d+–\d+ days', 16), 'delta_gamma': (r'^\d+–\d+ weeks\s+\d{4}:', 30), 'epsilon_beta': (r'^(spring|fall)\s+\w+\s+Brier', 6),
    'zeta_beta': (r'^\w+\s+\d{4}:', 80), 'theta_alpha': (r'^\S.*farms=', 4), 'beta_delta': (r'^\w+\s+h=\d', 18), 'delta_epsilon': (r'^\w+\s+\d{4}:', 20), 'zeta_gamma': (r'^\w+\s+\d{4}:', 10),
}
SPIN = '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'
BOLD, DIM, GREEN, YELLOW, RED, END = '\033[1m', '\033[2m', '\033[32m', '\033[33m', '\033[31m', '\033[0m'


def running():
    out = subprocess.run(['ps', '-axo', 'pid=,etime=,command='], capture_output=True, text=True).stdout
    rows = []
    for line in out.splitlines():
        parts = line.split(None, 2)
        if len(parts) < 3:
            continue
        pid, et, cmd = parts
        if any(w in cmd for w in WATCH) and 'status.py' not in cmd and 'grep' not in cmd and '/bin/zsh' not in cmd and 'sh -c' not in cmd:
            short = re.sub(r'^.*?(python[\d.]* |node )', '', cmd).split(' > ')[0][:90]
            if short not in [r[2] for r in rows]:
                rows.append((pid, et, short))
    return rows


def last_lines(path: Path, n=4):
    try:
        text = path.read_text(errors='replace').replace('\r', '\n')
    except OSError:
        return []
    lines = [l for l in text.splitlines() if l.strip() and 'Warning' not in l and not l.startswith('  ')]
    return lines[-n:]


def fold_progress(path: Path):
    """For a model log: (folds seen, folds expected, finished?), from the model's own progress lines."""
    try:
        text = path.read_text(errors='replace')
    except OSError:
        return None
    slug = next((s for s in FOLDS if path.stem.startswith(s)), None)
    pat, total = FOLDS.get(slug, (r'^\S+ (?:\d{4}|h=\d):', 0))
    folds = len(re.findall(pat, text, re.M))
    done = 'card →' in text or 'EXIT' in text
    return folds, total, done


def pbar(frac: float, width: int = 24) -> str:
    n = int(round(max(0.0, min(1.0, frac)) * width))
    return '#' * n + '.' * (width - n)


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
    tick = int(time.time() * 4) % len(SPIN)
    for p in logs[:6]:
        fp = fold_progress(p); age = (time.time() - p.stat().st_mtime) / 60
        folds, total, done = fp if fp else (0, 0, False)
        started = p.stat().st_ctime; elapsed = max(1.0, p.stat().st_mtime - started)
        is_running = not done and age < 3
        if done:
            tag = f"{GREEN}done{END}"
        elif is_running:
            eta = f"  ETA {elapsed / folds * (total - folds) / 60:.0f} min" if folds and total and folds < total else ''
            tag = f"{GREEN}{SPIN[tick]} running{END}{eta}"
        else:
            tag = f"{YELLOW}quiet {age:.0f} min{END}"
        prog = f"  [{pbar(folds / total if total else (1.0 if done else 0.0))}] {folds}/{total} folds" if total else (f"  [{pbar(1.0)}] done" if done else f"  [{pbar(0.0)}] working…")
        lines.append(f"  {BOLD}{p.stem}{END}  {tag}{prog}")
        for l in last_lines(p, 2):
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
            time.sleep(0.5)
    except KeyboardInterrupt:
        print()


if __name__ == '__main__':
    main()
