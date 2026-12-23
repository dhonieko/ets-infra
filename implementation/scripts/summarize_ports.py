#!/usr/bin/env python3
"""Summarize directional configured core link utilization; no energy claims."""
import argparse
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument('run_directory',type=Path)
a=p.parse_args()
cfg=json.loads((a.run_directory/'topology.json').read_text())
core={(e[end],e[end+'_port']) for e in cfg['links'] for end in ('a','b')}
groups=defaultdict(list)
with (a.run_directory/'ports.csv').open() as f:
    for row in csv.DictReader(f):
        key=(int(row['dpid']),int(row['port']))
        if key in core and row['tx_bps']:
            groups[key].append(float(row['tx_bps']))
with (a.run_directory/'summary_links.csv').open('w',newline='') as f:
    writer=csv.writer(f)
    writer.writerow(['dpid','port','samples','mean_tx_mbps','max_tx_mbps'])
    for key,values in sorted(groups.items()):
        writer.writerow([*key,len(values),statistics.mean(values)/1e6,max(values)/1e6])
print(a.run_directory/'summary_links.csv')
print('Do not sum both endpoints as end-to-end delivered throughput; use receiver iperf3 results.')
