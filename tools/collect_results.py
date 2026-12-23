#!/usr/bin/env python3
"""Copy logs from this lab's containers to a new directory on the compute."""
import argparse
from pathlib import Path
import subprocess
from docker_lab import discover
p=argparse.ArgumentParser();p.add_argument('--project-id');p.add_argument('--output',type=Path,required=True);a=p.parse_args()
if a.output.exists():raise SystemExit('Output directory already exists')
nodes=discover(a.project_id);a.output.mkdir(parents=True)
for name,cid in nodes.items():
    out=a.output/name;out.mkdir()
    subprocess.run(['docker','cp',cid+':/var/log/sdn/.',str(out)],check=True)
print(a.output)
