#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export SDN_METHOD="${SDN_METHOD:-M1}"
export SDN_ACTUATE="${SDN_ACTUATE:-0}"
case "$SDN_METHOD" in M0) app=controller/m0.py ;; M1) app=controller/m1.py ;; M2) app=controller/m2.py ;; *) echo 'SDN_METHOD must be M0, M1 or M2'; exit 2 ;; esac
case "$SDN_ACTUATE" in 0|1) ;; *) echo 'SDN_ACTUATE must be 0 or 1'; exit 2 ;; esac
export SDN_CONFIG="${SDN_CONFIG:-$PWD/config/topology.json}"
export SDN_LOGDIR="${SDN_LOGDIR:-$PWD/results/${SDN_METHOD}_$(date -u +%Y%m%dT%H%M%SZ)_$$}"
export PYTHONPATH="$PWD/controller${PYTHONPATH:+:$PYTHONPATH}"
export EVENTLET_NO_GREENDNS=yes
if [[ -d "$SDN_LOGDIR" ]]; then echo 'Refusing to overwrite an existing run directory'; exit 2; fi
mkdir -p "$SDN_LOGDIR"
cp "$SDN_CONFIG" "$SDN_LOGDIR/topology.json"
python -m pip freeze > "$SDN_LOGDIR/environment.txt"
python - <<'PY'
import datetime,json,os,platform
from pathlib import Path
metadata={k:os.environ[k] for k in ('SDN_METHOD','SDN_ACTUATE','SDN_CONFIG')}
metadata['started_utc']=datetime.datetime.now(datetime.timezone.utc).isoformat()
metadata['python']=platform.python_version()
(Path(os.environ['SDN_LOGDIR'])/'run_metadata.json').write_text(json.dumps(metadata,indent=2))
PY
ryu-manager --ofp-tcp-listen-port 6653 "$app" 2>&1 | tee "$SDN_LOGDIR/controller.log"
