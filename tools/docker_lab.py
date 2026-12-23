"""Shared Docker discovery limited by the project UUID and lab marker."""
import json
from pathlib import Path
import subprocess
ROOT=Path(__file__).resolve().parents[1]

def discover(project_id=None):
    project_id=project_id or json.loads((ROOT/'project_manifest.json').read_text())['project_id']
    ids=subprocess.check_output(['docker','ps','-q'],text=True).split()
    if not ids:raise RuntimeError('No running containers on this compute')
    rows=json.loads(subprocess.check_output(['docker','inspect',*ids],text=True))
    nodes={}
    for row in rows:
        env=dict(s.split('=',1) for s in row['Config'].get('Env',[]) if '=' in s)
        if env.get('SDN_LAB_ID')=='energy-sdn-v05' and env.get('SDN_PROJECT_ID')==project_id:
            name=env['SDN_NODE']
            if name in nodes:raise RuntimeError('Duplicate lab node '+name)
            nodes[name]=row['Id']
    expected={'CTRL','OVS1','OVS2','OVS3','OVS4','OVS5','h1','h2','h3','h4'}
    if set(nodes)!=expected:raise RuntimeError('Expected 10 running lab containers; found '+str(sorted(nodes)))
    return nodes

def run(nodes,name,args,check=True):
    return subprocess.run(['docker','exec',nodes[name],*args],capture_output=True,text=True,check=check)
