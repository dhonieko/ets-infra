#!/usr/bin/env python3
"""Dry-run by default; --apply configures a dedicated lab OVS node."""
import argparse
import ipaddress
import json
import shlex
import subprocess

p = argparse.ArgumentParser()
p.add_argument('--dpid', type=int, choices=range(1, 6), required=True)
p.add_argument('--controller', required=True, help='IPv4 address on OOB network')
p.add_argument('--apply', action='store_true')
a = p.parse_args()
ipaddress.IPv4Address(a.controller)
ports = range(1, 6) if a.dpid in (1, 4) else range(1, 3)
interfaces = ['eth%d' % x for x in ports]
commands = [ ['ovs-vsctl','--may-exist','add-br','br0'],
    ['ovs-vsctl','set','bridge','br0','protocols=OpenFlow13','other-config:datapath-id=%016x'%a.dpid],
    ['ovs-vsctl','set-fail-mode','br0','secure'],
    ['ovs-vsctl','set','bridge','br0','other-config:disable-in-band=true','stp_enable=false'],
    ['ovs-vsctl','set-controller','br0','tcp:%s:6653'%a.controller] ]
for n in ports:
    iface = 'eth%d' % n
    access = a.dpid in (1,4) and n in (1,2)
    rate = '1000mbit' if access else '100mbit'
    commands.extend([
        ['ip','link','set',iface,'up'],
        ['ovs-vsctl','--may-exist','add-port','br0',iface,'--','set','interface',iface,'ofport_request=%s'%n],
        ['tc','qdisc','replace','dev',iface,'root','tbf','rate',rate,'burst','1mb' if access else '64kb','latency','50ms']])
commands.append(['ip','link','set','br0','up'])
if a.apply:
    defaults=json.loads(subprocess.check_output(['ip','-j','route','show','default']))
    if any(r.get('dev') in interfaces for r in defaults):
        raise SystemExit('REFUSED: a data interface carries a default route. Check adapter mapping.')
    for iface in interfaces:
        records=json.loads(subprocess.check_output(['ip','-j','-4','addr','show','dev',iface]))
        if any(r.get('addr_info') for r in records):
            raise SystemExit('REFUSED: %s has IPv4 address. Keep management on eth0.'%iface)
    existing=subprocess.run(['ovs-vsctl','list-ports','br0'],capture_output=True,text=True)
    if existing.returncode == 0 and set(existing.stdout.split()) - set(interfaces):
        raise SystemExit('REFUSED: br0 contains unexpected ports; inspect dedicated lab node first.')
for cmd in commands:
    print(shlex.join(cmd), flush=True)
    if a.apply:
        subprocess.run(cmd,check=True)
