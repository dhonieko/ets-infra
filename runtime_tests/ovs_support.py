#!/usr/bin/env python3
"""Real Ryu + OVS dummy/TCP-stream integration; no kernel network namespaces.
No iperf/ping/QoS or physical-power claims are supported by this harness.
"""
import argparse
import csv
import json
import os
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import time
import traceback

PACKAGE = Path(__file__).resolve().parents[1]
ROOT = Path(os.environ['SDN_OVS_BACKEND']).resolve()
BASE = PACKAGE / 'implementation'


def wait_for(predicate, timeout=10, tick=.1):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        value=predicate()
        if value:return value
        time.sleep(tick)
    raise AssertionError('Condition timed out after %ss'%timeout)


def mac_bytes(mac):return bytes.fromhex(mac.replace(':',''))


def frame(src=1,dst=3,sport=10001,dport=5001,arp=False):
    sm='02:00:00:00:00:%02x'%src
    dm='02:00:00:00:00:%02x'%dst
    sip=socket.inet_aton('10.0.0.%d'%src);dip=socket.inet_aton('10.0.0.%d'%dst)
    if arp:
        b=mac_bytes('ff:ff:ff:ff:ff:ff')+mac_bytes(sm)+struct.pack('!H',0x806)
        b+=struct.pack('!HHBBH',1,0x800,6,4,1)+mac_bytes(sm)+sip+b'\0'*6+dip
    else:
        payload=b'SDN-LAB-INTEGRATION'*2
        udp=struct.pack('!HHHH',sport,dport,len(payload)+8,0)+payload
        ip=struct.pack('!BBHHHBBH4s4s',0x45,0,20+len(udp),123,0,64,17,0,sip,dip)
        words=struct.unpack('!10H',ip);total=sum(words)
        while total>>16:total=(total&65535)+(total>>16)
        ip=ip[:10]+struct.pack('!H',(~total)&65535)+ip[12:]
        b=mac_bytes(dm)+mac_bytes(sm)+struct.pack('!H',0x800)+ip+udp
    return b.ljust(60,b'\0').hex()


def pcap_packets(path):
    if not path.exists():return []
    data=path.read_bytes()
    if len(data)<24:return []
    endian='<' if data[:4] in (b'\xd4\xc3\xb2\xa1',b'\x4d\x3c\xb2\xa1') else '>'
    pos=24;packets=[]
    while pos+16<=len(data):
        _,_,size,_=struct.unpack(endian+'IIII',data[pos:pos+16]);pos+=16
        if pos+size>len(data):break
        packets.append(data[pos:pos+size]);pos+=size
    return packets


class Lab:
    def __init__(self, output, method, actuate, small_capacity=False, profile="fast"):
        self.output=output.resolve();self.output.mkdir(parents=True)
        self.runtime=self.output/'runtime';self.runtime.mkdir()
        self.logs=self.output/'controller';self.logs.mkdir()
        self.processes=[];self.files=[]
        self.env=os.environ.copy()
        self.env.update(OVS_RUNDIR=str(self.runtime),EVENTLET_NO_GREENDNS='yes',
            PYTHONPATH=str(BASE/'controller'),SDN_LOGDIR=str(self.logs),SDN_ACTUATE=str(int(actuate)))
        self.cfg=json.loads((BASE/'config/topology.json').read_text())
        self.cfg['integration_profile']=profile
        if profile == 'fast':
            self.cfg['poll_seconds']=.25
            self.cfg['energy'].update(idle_hold_seconds=2,minimum_dwell_seconds=.5,
                startup_grace_seconds=2,stats_max_age_seconds=2,flow_max_age_seconds=2,
                transition_timeout_seconds=4)
        if small_capacity:
            for e in self.cfg['links']:e['capacity_mbps']=.005
        cfgpath=self.output/'integration_topology.json';cfgpath.write_text(json.dumps(self.cfg,indent=2))
        self.env['SDN_CONFIG']=str(cfgpath)
        self.command_log=(self.output/'commands.jsonl').open('w');self.files.append(self.command_log)
        self.method=method
        self.ports=set()
        self.dbport=self.freeport()
        self.bridgeports={n:self.freeport() for n in range(1,6)}
    def freeport(self):
        while True:
            with socket.socket() as sock:
                sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
            if port not in self.ports:
                self.ports.add(port)
                return port
    def target(self,node):return 'tcp:127.0.0.1:%d'%self.bridgeports[node]
    def tool(self,name):
        where='ovsdb' if name in ('ovsdb-tool','ovsdb-server') else ('vswitchd' if name=='ovs-vswitchd' else 'utilities')
        return str(ROOT/where/name)
    def cmd(self,args,check=True):
        r=subprocess.run(args,env=self.env,text=True,capture_output=True,timeout=8)
        self.command_log.write(json.dumps(dict(t=time.time(),argv=args,code=r.returncode,
                                      stdout=r.stdout,stderr=r.stderr))+'\n');self.command_log.flush()
        if check and r.returncode:raise RuntimeError('Command failed: %s\n%s'%(args,r.stderr))
        return r.stdout
    def spawn(self,args,name):
        f=(self.output/(name+'.log')).open('w');self.files.append(f)
        p=subprocess.Popen(args,env=self.env,stdout=f,stderr=subprocess.STDOUT)
        self.processes.append(p);return p
    def vsctl(self,*args):return self.cmd([self.tool('ovs-vsctl'),'--db=tcp:127.0.0.1:%d'%self.dbport,'--timeout=5',*args])
    def ofctl(self,node,*args):return self.cmd([self.tool('ovs-ofctl'),'-O','OpenFlow13',*args,self.target(node)])
    def portmod(self,node,port,up):
        return self.cmd([self.tool('ovs-ofctl'),'-O','OpenFlow13','mod-port',
                        self.target(node),str(port),'up' if up else 'down'])
    def start(self):
        schema=ROOT/'environment/openvswitch-3.3.0/vswitchd/vswitch.ovsschema'
        self.cmd([self.tool('ovsdb-tool'),'create',str(self.runtime/'conf.db'),str(schema)])
        self.spawn([self.tool('ovsdb-server'),str(self.runtime/'conf.db'),
                    '--remote=ptcp:%d:127.0.0.1'%self.dbport,'--no-chdir',
                    '--unixctl=none'],'ovsdb')
        time.sleep(.3)
        self.vsctl('--no-wait','init')
        self.spawn([self.tool('ovs-vswitchd'),'tcp:127.0.0.1:%d'%self.dbport,
                    '--enable-dummy','--no-chdir','--unixctl=none'],'vswitchd')
        time.sleep(.3)
        for n in range(1,6):
            self.vsctl('add-br','br%d'%n,'--','set','bridge','br%d'%n,
                       'datapath_type=dummy','protocols=OpenFlow13',
                       'other-config:datapath-id=%016x'%n,'other-config:disable-in-band=true',
                       '--','set-fail-mode','br%d'%n,'secure')
        for e in self.cfg['links']:
            # Actual Ethernet frames are carried between dummy endpoints via loopback TCP streams.
            link_port=self.freeport()
            for side,option in [('a','pstream=ptcp:%d:127.0.0.1'%link_port),('b','stream=tcp:127.0.0.1:%d'%link_port)]:
                n,p=e[side],e[side+'_port'];name='s%dp%d'%(n,p)
                self.vsctl('add-port','br%d'%n,name,'--','set','Interface',name,'type=dummy',
                           'ofport_request=%d'%p,'options:'+option)
        for h in self.cfg['hosts']:
            name='s%dp%d'%(h['switch'],h['port'])
            self.vsctl('add-port','br%d'%h['switch'],name,'--','set','Interface',name,
                       'type=dummy','ofport_request=%d'%h['port'],
                       'options:tx_pcap='+str(self.output/(h['name']+'_egress.pcap')))
        # OVS >=2.11 dummy ports start administratively up.
        # Reserve and release a local ephemeral TCP port; all processes share this harness network.
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));listen=sock.getsockname()[1]
        python=ROOT/'environment/ryu38/bin/python'
        self.spawn([str(python),'-m','ryu.cmd.manager','--ofp-tcp-listen-port',str(listen),
                   str(BASE/'controller'/(self.method.lower()+'.py'))],'ryu')
        for n in range(1,6):self.vsctl('set-controller','br%d'%n,'tcp:127.0.0.1:%d'%listen,'ptcp:%d:127.0.0.1'%self.bridgeports[n])
        wait_for(lambda:self.read_csv('controller') and self.read_csv('controller')[-1]['connected_switches']=='5',15)
        time.sleep(1)
        self.snapshot('initial')
    def read_csv(self,name):
        p=self.logs/(name+'.csv')
        if not p.exists():return []
        with p.open() as f:return list(csv.DictReader(f))
    def inject(self,src=1,dst=3,sport=10001,dport=5001,arp=False):
        h=next(h for h in self.cfg['hosts'] if h['name']=='h%d'%src)
        self.cmd([self.tool('ovs-ofctl'),'-O','OpenFlow13','packet-out',self.target(h['switch']),
                  str(h['port']),'table',frame(src,dst,sport,dport,arp)])
    def received(self,host):return len(pcap_packets(self.output/('h%d_egress.pcap'%host)))
    def states(self):
        rows=self.read_csv('energy')
        return dict(p.split(':') for p in rows[-1]['states'].split(';')) if rows else {}
    def snapshot(self,label):
        target=self.output/'snapshots';target.mkdir(exist_ok=True)
        for n in range(1,6):
            for what in ('show','dump-flows','dump-ports'):
                (target/('%s_br%d_%s.txt'%(label,n,what))).write_text(self.ofctl(n,what))
    def close(self):
        for p in reversed(self.processes):
            if p.poll() is None:p.terminate()
        for p in reversed(self.processes):
            try:p.wait(timeout=5)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        for f in self.files:f.close()

