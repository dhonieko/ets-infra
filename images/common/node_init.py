#!/usr/bin/env python3
"""Dedicated GNS3 container initialization; --dry-run performs no mutation."""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import time


def commands(role,number,cfg):
    if role not in ('controller','ovs','host'):raise ValueError('Invalid SDN_ROLE')
    if role=='ovs' and number not in range(1,6):raise ValueError('Invalid dpid')
    if role=='host' and number not in range(1,5):raise ValueError('Invalid host ID')
    management=10 if role=='controller' else (10+number if role=='ovs' else 20+number)
    cmds=[['ip','link','set','eth0','up'],['ip','addr','replace','192.168.56.%d/24'%management,'dev','eth0']]
    interfaces=['eth0']
    if role=='controller':return cmds,interfaces
    if role=='host':
        h=next(h for h in cfg['hosts'] if h['name']=='h%d'%number)
        interfaces+=['eth1']
        cmds += [['ip','link','set','eth1','down'],['ip','link','set','eth1','address',h['mac']],
                 ['ip','addr','replace',h['ip']+'/24','dev','eth1'],['ip','link','set','eth1','up'],
                 ['tc','qdisc','replace','dev','eth1','root','tbf','rate','1000mbit','burst','1mb','latency','50ms']]
    else:
        data=range(1,6) if number in (1,4) else range(1,3)
        interfaces+=['eth%d'%p for p in data]
        cmds += [['ovs-vsctl','--may-exist','add-br','br0'],
                 ['ovs-vsctl','set','bridge','br0','protocols=OpenFlow13','other-config:datapath-id=%016x'%number,
                  'other-config:disable-in-band=true','stp_enable=false'],
                 ['ovs-vsctl','set-fail-mode','br0','secure'],
                 ['ovs-vsctl','set-controller','br0','tcp:192.168.56.10:6653']]
        for port in data:
            iface='eth%d'%port;access=number in (1,4) and port in (1,2)
            cmds += [['ip','link','set',iface,'up'],
                     ['ovs-vsctl','--may-exist','add-port','br0',iface,'--','set','interface',iface,'ofport_request=%d'%port],
                     ['tc','qdisc','replace','dev',iface,'root','tbf','rate','1000mbit' if access else '100mbit',
                      'burst','1mb' if access else '64kb','latency','50ms']]
        cmds += [['ip','link','set','br0','up']]
    return cmds,interfaces


def main():
    p=argparse.ArgumentParser();p.add_argument('--dry-run',action='store_true')
    p.add_argument('--config',type=Path,default=Path('/opt/sdn/implementation/config/topology.json'))
    a=p.parse_args();role=os.environ.get('SDN_ROLE','');number=int(os.environ.get('SDN_DPID','0'))
    cfg=json.loads(a.config.read_text());cmds,interfaces=commands(role,number,cfg)
    if not a.dry_run:
        deadline=time.monotonic()+30
        while not all((Path('/sys/class/net')/i).exists() for i in interfaces):
            if time.monotonic()>deadline:raise SystemExit('GNS3 data adapters missing: '+str(interfaces))
            time.sleep(.2)
        Path('/var/log/sdn').mkdir(parents=True,exist_ok=True)
        if role=='ovs':
            subprocess.run(['/opt/sdn/bin/ovs_start.sh'],check=True)
        # Fix MTU and best-effort disable offloads on lab data adapters.
        for iface in interfaces[1:]:
            subprocess.run(['ip','link','set',iface,'mtu','1500'],check=True)
            for feature in ('tso','gso','gro','tx','rx'):
                subprocess.run(['ethtool','-K',iface,feature,'off'],check=False)
    for cmd in cmds:
        print(shlex.join(cmd),flush=True)
        if not a.dry_run:subprocess.run(cmd,check=True)
    if not a.dry_run:
        if role=='ovs':
            rows=json.loads(subprocess.check_output(['ovs-vsctl','--format=json','--columns=name,ofport','list','Interface']))
            actual={r[0]:r[1] for r in rows['data']}
            for iface in interfaces[1:]:
                if actual.get(iface)!=int(iface[3:]):raise SystemExit('OpenFlow port mismatch: '+iface)
        Path('/var/log/sdn/startup.json').write_text(json.dumps(dict(role=role,number=number,interfaces=interfaces,ok=True)))
        print('SDN node initialized:',role,number,flush=True)
if __name__=='__main__':main()
