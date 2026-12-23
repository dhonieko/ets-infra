#!/usr/bin/env python3
"""Report last logged modeled energy, never physical electricity measurements."""
import argparse
import csv
import json
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('run_directory',type=Path)
a=p.parse_args()
with (a.run_directory/'energy.csv').open() as f:
    rows=list(csv.DictReader(f))
if not rows:raise SystemExit('No energy samples; run M1 first')
last=rows[-1]
reference=float(last['all_active_reference_j'])
total=float(last['modeled_total_j'])
summary=dict(label='ILLUSTRATIVE MODEL ESTIMATE, NOT MEASURED DEVICE ENERGY',
    last_logged_unix_s=float(last['unix_s']),mode=last['mode'],
    operating_j=float(last['modeled_operating_j']),transition_attempts_j=float(last['modeled_transition_j']),
    total_j=total,all_active_same_window_reference_j=reference,
    modeled_saving_pct=None if reference==0 else 100*(reference-total)/reference,
    last_states=last['states'],unknown_core_ports=int(last['unknown_core_ports']))
path=a.run_directory/'summary_energy.json'
path.write_text(json.dumps(summary,indent=2)+'\n')
print(path)
print(json.dumps(summary,indent=2))
print('Reference is a same-time all-active model, not a separate measured M0 experiment.')
