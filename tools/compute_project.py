#!/usr/bin/env python3
"""Read GNS3 computes and create a copy of the project assigned to one compute.
Does not mutate a running project or change server settings.
"""
import argparse
import json
from pathlib import Path
import urllib.request
import zipfile
p=argparse.ArgumentParser()
p.add_argument('--server',default='http://127.0.0.1:3080')
p.add_argument('--list',action='store_true')
p.add_argument('--compute-id')
p.add_argument('--input',type=Path,default=Path(__file__).resolve().parents[1]/'project/EnergyAwareSDN_Hybrid_M2/EnergyAwareSDN_Hybrid_M2.gns3')
p.add_argument('--output',type=Path,default=Path('EnergyAwareSDN_Hybrid_M2_compute.gns3'))
a=p.parse_args()
with urllib.request.urlopen(a.server.rstrip('/')+'/v2/computes',timeout=10) as r:computes=json.load(r)
if a.list:
    print(json.dumps([{k:c.get(k) for k in ('compute_id','name','connected','platform')} for c in computes],indent=2));raise SystemExit(0)
if not a.compute_id:raise SystemExit('Specify --compute-id using an ID from --list')
match=[c for c in computes if c.get('compute_id')==a.compute_id]
if len(match)!=1 or match[0].get('connected') is not True:raise SystemExit('Selected compute is missing or disconnected')
if a.output.exists():raise SystemExit('Output already exists')
project=json.loads(a.input.read_text())
for n in project['topology']['nodes']:n['compute_id']=a.compute_id
project['topology']['computes']=[]
a.output.write_text(json.dumps(project,indent=2)+'\n')
print(a.output)
print('Open this .gns3 on the same GNS3 controller. Docker images must exist on the selected compute.')
