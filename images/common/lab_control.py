#!/usr/bin/env python3
"""Start/stop only the Ryu process registered by this dedicated controller node."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import time
import uuid

PIDFILE=Path('/var/run/sdn-controller.json')
ROOT=Path('/opt/sdn/implementation')

def status():
    if not PIDFILE.exists():return {'running':False}
    record=json.loads(PIDFILE.read_text());pid=record['pid']
    try:
        cmd=Path('/proc/%d/cmdline'%pid).read_bytes()
        record['running']=b'/opt/ryu/bin/ryu-manager' in cmd
    except OSError:record['running']=False
    return record

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['start','stop','status'])
    p.add_argument('--method',choices=['M0','M1','M2'],default='M0')
    p.add_argument('--routing',choices=['hybrid','dijkstra'],default='hybrid',help='M2 only: same-cost Dijkstra ablation or hybrid')
    p.add_argument('--seed',type=int,default=42,help='M2 ACO random seed')
    p.add_argument('--mode',choices=['shadow','actuate'],default='shadow');a=p.parse_args()
    if os.environ.get('SDN_ROLE')!='controller':raise SystemExit('Run only on CTRL')
    old=status()
    if a.action=='status':print(json.dumps(old,indent=2));return
    if a.action=='stop':
        if old.get('running'):
            os.killpg(old['pid'],signal.SIGTERM)
            for _ in range(30):
                if not status().get('running'):break
                time.sleep(.1)
            if status().get('running'):raise SystemExit('Controller did not stop; inspect its log')
        print(json.dumps(status(),indent=2));return
    if old.get('running'):raise SystemExit('A registered Ryu controller is already running; stop it first')
    stamp=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())
    run=Path('/var/log/sdn/results')/(a.method+'_'+a.mode+'_'+stamp+'_'+uuid.uuid4().hex[:6])
    run.mkdir(parents=True,exist_ok=False)
    cfg=ROOT/'config/topology.json';(run/'topology.json').write_bytes(cfg.read_bytes())
    env=os.environ.copy();env.update(SDN_CONFIG=str(cfg),SDN_LOGDIR=str(run),EVENTLET_NO_GREENDNS='yes',
          SDN_M2_ROUTING=a.routing,SDN_ACO_SEED=str(a.seed),
          SDN_ACTUATE='1' if a.method in ('M1','M2') and a.mode=='actuate' else '0',PYTHONPATH=str(ROOT/'controller'))
    subprocess.run(['/opt/ryu/bin/python','-m','pip','freeze','--all'],stdout=(run/'environment.txt').open('w'),check=True)
    metadata={'method':a.method,'mode':a.mode,'routing':a.routing if a.method=='M2' else None,
              'aco_seed':a.seed if a.method=='M2' else None,'project_id':os.environ.get('SDN_PROJECT_ID'),
              'started_utc':stamp,'source_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'controller').glob('*.py')}}
    (run/'metadata.json').write_text(json.dumps(metadata,indent=2))
    with (run/'controller.log').open('w') as log:
        proc=subprocess.Popen(['/opt/ryu/bin/ryu-manager','--ofp-tcp-listen-port','6653',
                               str(ROOT/'controller'/(a.method.lower()+'.py'))],env=env,stdout=log,
                               stderr=subprocess.STDOUT,start_new_session=True)
    PIDFILE.write_text(json.dumps({'pid':proc.pid,'run_directory':str(run),'method':a.method,'mode':a.mode}))
    time.sleep(1)
    if proc.poll() is not None:raise SystemExit('Ryu exited; inspect '+str(run/'controller.log'))
    print(json.dumps(status(),indent=2))
if __name__=='__main__':main()
