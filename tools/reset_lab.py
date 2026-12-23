#!/usr/bin/env python3
"""Stop this lab's registered controller and restore only configured core ports."""
import argparse
from docker_lab import discover,run
p=argparse.ArgumentParser();p.add_argument('--project-id');p.add_argument('--apply',action='store_true');a=p.parse_args()
nodes=discover(a.project_id)
if not a.apply:
    print('Dry-run: stop registered CTRL process; restore core ports on OVS1–5; keep management/access configuration.');raise SystemExit(0)
print(run(nodes,'CTRL',['python3','/opt/sdn/bin/lab_control.py','stop']).stdout)
for n in range(1,6):
    print(run(nodes,'OVS%d'%n,['python3','/opt/sdn/implementation/scripts/restore_core_ports.py','--dpid',str(n),'--apply']).stdout)
print('Core ports restored. Start a fresh M0/M1/M2 run on CTRL.')
