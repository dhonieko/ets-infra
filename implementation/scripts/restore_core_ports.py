#!/usr/bin/env python3
"""Restore configured core ports on one dedicated lab switch, dry-run by default.
Stop the controller first. Management/access ports are never selected.
"""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
p=argparse.ArgumentParser()
p.add_argument('--dpid',type=int,choices=range(1,6),required=True)
p.add_argument('--apply',action='store_true')
a=p.parse_args()
c=json.loads((Path(__file__).resolve().parents[1]/'config/topology.json').read_text())
ports=sorted({e[end+'_port'] for e in c['links'] for end in ('a','b') if e[end]==a.dpid})
for port in ports:
    command=['ovs-ofctl','-O','OpenFlow13','mod-port','br0',str(port),'up']
    print(shlex.join(command),flush=True)
    if a.apply:subprocess.run(command,check=True)
