#!/usr/bin/env python3
"""Illustrative policy replay with synthetic telemetry, not a GNS3 experiment."""
import argparse
import csv
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'controller'))
from energy_core import IdlePolicy, energy_path, ends, modeled_power, edge_ids_for_path

p=argparse.ArgumentParser()
p.add_argument('--output',type=Path,default=Path('results_offline_demo'))
a=p.parse_args()
if a.output.exists():raise SystemExit('Choose a new --output directory; existing results are never overwritten')
a.output.mkdir(parents=True)
c=json.loads((Path(__file__).resolve().parents[1]/'config/topology.json').read_text())
policy=IdlePolicy(c,0)
for key in policy.links:policy.observe(key,True,False,True,0)
acks=[]
energy=0.0
transitions=0.0
rows=[]
for t in range(0,502,2):
    for when,key,wake in list(acks):
        if t>=when:
            policy.observe(key,wake,not wake,True,t)
            acks.remove((when,key,wake))
    high=260 <= t < 320
    protected={'L1','L2'}
    if 270 <= t < 360: protected.update({'L3','L4'})
    telemetry={key:dict(time=t,idle=key not in protected,
               util=(.8 if high and key in ('L1','L2') else (.1 if key in protected else 0)))
               for key in policy.links}
    action=''
    candidate=policy.choose_sleep(telemetry,protected,True,False,t)
    if policy.congested(telemetry,t):
        candidate=None
        states=policy.states()
        for key,row in telemetry.items():
            if row['util']>.75 and states[key]=='ACTIVE':states[key]='BUSY'
        path=energy_path(c,1,4,{1,2,3,4,5},states,{k:v['util'] for k,v in telemetry.items()},True)
        if path:
            keys=[key for key in edge_ids_for_path(c,path) if policy.states()[key]=='SLEEP']
            for key in keys:
                if policy.request(key,True,t):
                    acks.append((t+2,key,True));transitions+=c['energy']['transition_j_per_link']
                    action+='WAKE '+key+';'
    if candidate and policy.request(candidate,False,t):
        acks.append((t+2,candidate,False));transitions+=c['energy']['transition_j_per_link']
        action+='SLEEP '+candidate+';'
    down={port for e in c['links'] if policy.states()[e['id']]=='SLEEP' for port in ends(e)}
    power=modeled_power(c,down)
    if t<500:energy+=power*2
    rows.append([t,'SYNTHETIC_POLICY_REPLAY',action,power,energy,transitions,
                 ';'.join(k+':'+v for k,v in policy.states().items())])
with (a.output/'synthetic_policy_replay.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['seconds','label','action','assumed_w','integrated_operating_j',
                               'assumed_transition_j','states']);w.writerows(rows)
print('SYNTHETIC LOGIC DEMO: no network, packets, power meter or performance measurements.')
for row in rows:
    if row[2]:print('t=%3ds %s'%(row[0],row[2]))
print(a.output/'synthetic_policy_replay.csv')
