#!/usr/bin/env bash
# Run the MODIS pull (pipeline/modis.py) on a server you can ssh into, and bring the results back.
#
#   pipeline/remote_modis.sh push   user@host [remote_dir]      copy the puller, the county list and what is already pulled
#   pipeline/remote_modis.sh start  user@host [remote_dir] [N]  start the pull there with N workers (default 24), detached
#   pipeline/remote_modis.sh status user@host [remote_dir]      the live progress line and whether it is still running
#   pipeline/remote_modis.sh stop   user@host [remote_dir]      stop it (it resumes from where it was on the next start)
#   pipeline/remote_modis.sh fetch  user@host [remote_dir]      copy the pulled files back here (safe to run while it runs)
#
# remote_dir defaults to ~/agrigine-modis. The server needs python3 (3.10+), ssh key access and outbound HTTPS; nothing
# else. The pull writes data/national/raw/modis/<fips>.json per county and, when every county is done,
# data/national/modis/modis_county.parquet; `fetch` brings both back, and `python3 pipeline/modis.py` here then finishes
# any stragglers and writes the parquet if the remote run was stopped early.
set -euo pipefail

cmd=${1:-}; host=${2:-}; rdir=${3:-agrigine-modis}; workers=${4:-24}
here=$(cd "$(dirname "$0")/.." && pwd)
[[ -n "$cmd" && -n "$host" ]] || { sed -n '2,13p' "$0"; exit 1; }

case "$cmd" in
  push)
    ssh "$host" "mkdir -p '$rdir/pipeline' '$rdir/data/national/counties' '$rdir/data/national/raw/modis' '$rdir/data/national/modis'"
    rsync -az "$here/pipeline/common.py" "$here/pipeline/modis.py" "$host:$rdir/pipeline/"
    rsync -az "$here/data/national/counties/counties.parquet" "$host:$rdir/data/national/counties/"
    rsync -az "$here/data/national/raw/modis/" "$host:$rdir/data/national/raw/modis/"
    echo "pushed to $host:$rdir ($(ls "$here/data/national/raw/modis" | wc -l | tr -d ' ') counties already pulled)"
    ;;
  start)
    ssh "$host" bash -s "$rdir" "$workers" <<'REMOTE'
      set -e; cd "$1"
      if [ ! -x .venv/bin/python ]; then python3 -m venv .venv && .venv/bin/pip install -q --upgrade pip && .venv/bin/pip install -q requests pandas numpy pyarrow; fi
      if pgrep -f "pipeline/modis.py" > /dev/null; then echo "already running"; exit 0; fi
      nohup .venv/bin/python pipeline/modis.py --workers "$2" > modis.log 2>&1 < /dev/null &
      sleep 2; echo "started with $2 workers (pid $!); log: $1/modis.log"
REMOTE
    ;;
  status)
    ssh "$host" bash -s "$rdir" <<'REMOTE'
      cd "$1" 2>/dev/null || { echo "nothing pushed yet"; exit 0; }
      if pgrep -f "pipeline/modis.py" > /dev/null; then echo "running"; else echo "not running"; fi
      echo "$(ls data/national/raw/modis 2>/dev/null | wc -l | tr -d ' ') county files; parquet: $(ls data/national/modis/modis_county.parquet 2>/dev/null || echo 'not yet')"
      [ -f modis.log ] && tr '\r' '\n' < modis.log | grep -v '^\s*$' | tail -3
REMOTE
    ;;
  stop)
    ssh "$host" "pkill -INT -f 'pipeline/modis.py' && echo stopped || echo 'was not running'"
    ;;
  fetch)
    rsync -az "$host:$rdir/data/national/raw/modis/" "$here/data/national/raw/modis/"
    rsync -az --ignore-missing-args "$host:$rdir/data/national/modis/" "$here/data/national/modis/" 2>/dev/null || true
    echo "fetched: $(ls "$here/data/national/raw/modis" | wc -l | tr -d ' ') county files here; $(ls "$here/data/national/modis/modis_county.parquet" 2>/dev/null || echo 'parquet not yet')"
    ;;
  *) echo "unknown command: $cmd"; exit 1 ;;
esac
