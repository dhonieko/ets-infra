"""Contract tests using explicit Ryu test doubles; NOT a real OpenFlow integration test."""
import importlib
import json
import logging
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'controller'))

class FakeApp:
    def __init__(self, *a, **kw): self.logger = logging.getLogger('test')

class Events(types.ModuleType):
    def __getattr__(self, name):
        return type(name, (), {})

names=['ryu','ryu.base','ryu.base.app_manager','ryu.controller','ryu.controller.handler',
       'ryu.ofproto','ryu.ofproto.ofproto_v1_3','ryu.lib','ryu.lib.hub','ryu.lib.packet']
fakes={name:types.ModuleType(name) for name in names}
fakes['ryu.controller.ofp_event']=Events('ryu.controller.ofp_event')
fakes['ryu.base.app_manager'].RyuApp=FakeApp
fakes['ryu.controller.handler'].CONFIG_DISPATCHER='config'
fakes['ryu.controller.handler'].MAIN_DISPATCHER='main'
fakes['ryu.controller.handler'].DEAD_DISPATCHER='dead'
fakes['ryu.controller.handler'].set_ev_cls=lambda *args,**kwargs: lambda f:f
fakes['ryu.ofproto.ofproto_v1_3'].OFP_VERSION=4
fakes['ryu.lib.hub'].spawn=lambda *a,**k:None
fakes['ryu.lib.hub'].sleep=lambda *a,**k:None
for name in ('packet','ethernet','arp','ipv4','tcp','udp'):
    fakes['ryu.lib.packet.'+name]=types.ModuleType('ryu.lib.packet.'+name)
with patch.dict(sys.modules, fakes):
    mod=importlib.import_module('m1')

class Parser:
    def __getattr__(self, kind):
        def build(*args,**kwargs):
            return types.SimpleNamespace(kind=kind, args=args, **kwargs)
        return build

class Datapath:
    def __init__(self, node):
        self.id=node
        self.ofproto_parser=Parser()
        self.ofproto=types.SimpleNamespace(OFPPC_PORT_DOWN=1,OFPPS_LINK_DOWN=1,
             OFPMPF_REPLY_MORE=1,OFPP_CONTROLLER=0xfffffffd,OFPP_NORMAL=0xfffffffa,
             OFPP_FLOOD=0xfffffffb,OFPP_ALL=0xfffffffc,OFPP_ANY=0xffffffff,
             OFPG_ANY=0xffffffff,OFPTT_ALL=255,OFPFC_DELETE=3,OFPP_MAX=0xffffff00,
             OFP_NO_BUFFER=0xffffffff,OFPIT_APPLY_ACTIONS=4,OFPCML_NO_BUFFER=0xffff)
        self.sent=[]
        self.xid=100
    def set_xid(self, msg):
        self.xid+=1
        msg.xid=self.xid
    def send_msg(self,msg):self.sent.append(msg)

class ContractTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{'SDN_CONFIG':str(ROOT/'config/topology.json'),
                             'SDN_LOGDIR':self.temp.name,'SDN_ACTUATE':'1'})
        self.env.start()
        self.app=mod.M1()
        self.app.dps={n:Datapath(n) for n in range(1,6)}
        for e in self.app.cfg['links']:
            for node, port in mod.ends(e):
                self.desc(node,port,0)
        for dp in self.app.dps.values(): dp.sent.clear()
    def tearDown(self):
        for f in self.app.files:f.close()
        self.env.stop()
        self.temp.cleanup()
    def desc(self,node,port,config):
        d=types.SimpleNamespace(port_no=port,config=config,state=0,
             hw_addr='02:aa:00:00:%02x:%02x'%(node,port))
        self.app.update_port(self.app.dps[node],d)
    def mods(self):
        return [m for d in self.app.dps.values() for m in d.sent if m.kind=='OFPPortMod']
    def sleep_confirm(self,key='L3'):
        self.app.command([key],False,'test')
        for node,port in mod.ends(self.app.by_id[key]):self.desc(node,port,1)
    def test_portmod_uses_reported_mac_and_only_down_bit(self):
        self.app.command(['L3'],False,'test')
        messages=self.mods()
        self.assertEqual(len(messages),2)
        for m in messages:
            self.assertEqual((m.mask,m.config,m.advertise),(1,1,0))
            self.assertNotEqual(m.port_no,0)
            self.assertTrue(m.hw_addr.startswith('02:aa:'))
    def test_shadow_sends_no_portmod(self):
        self.app.actuate=False
        self.app.command(['L3'],False,'test')
        self.assertEqual(self.mods(),[])
        self.assertEqual(self.app.policy.states()['L3'],'ACTIVE')
    def test_expected_sleep_does_not_flush_flow_rules(self):
        self.app.pending[999]={'dummy':True}
        self.sleep_confirm()
        self.assertIn(999,self.app.pending)
        self.assertEqual(self.app.policy.states()['L3'],'SLEEP')
    def test_external_down_does_flush_and_not_owned(self):
        self.app.pending[999]={'dummy':True}
        self.desc(1,4,1)
        self.assertFalse(self.app.pending)
        self.assertEqual(self.app.policy.states()['L3'],'FAILED')
        self.assertFalse(self.app.policy.links['L3']['owned'])
    def test_wake_confirm_before_routing_eligibility(self):
        self.sleep_confirm()
        self.app.command(['L3'],True,'test')
        self.assertEqual(self.app.policy.states()['L3'],'WAKING')
        self.desc(1,4,0)
        self.assertEqual(self.app.policy.states()['L3'],'WAKING')
        self.desc(3,1,0)
        self.assertEqual(self.app.policy.states()['L3'],'ACTIVE')
    def test_fail_open_restores_owned_links_only(self):
        self.sleep_confirm()
        before={id(m) for m in self.mods()}
        self.app.fail_open('test failure')
        self.assertTrue(self.app.faulted)
        self.assertTrue(self.app.policy.disabled)
        new=[m for m in self.mods() if id(m) not in before]
        self.assertEqual(len(new),2)
        self.assertTrue(all(m.config==0 for m in new))
    def test_recent_install_protects_path_from_stale_flow_snapshot(self):
        self.app.route_installed(1,[1,2,4],{}, {})
        protected,fresh=self.app.protected_edges(mod.time.monotonic())
        self.assertEqual(protected,{'L1','L2'})
        self.assertFalse(fresh)
    def test_multipart_complete_only_then_commit(self):
        dp=self.app.dps[1]; now=mod.time.monotonic()
        self.app.flow_requests[(1,111)]=(now,dp)
        body=[types.SimpleNamespace(priority=10,match={'in_port':3},instructions=[])]
        def reply(flags,body):
            self.app.flow_stats(types.SimpleNamespace(msg=types.SimpleNamespace(
                datapath=dp,xid=111,flags=flags,body=body)))
        reply(1,body)
        self.assertNotIn(1,self.app.flow_snapshots)
        reply(0,[])
        self.assertEqual(self.app.flow_snapshots[1][1],{'L1'})
    def test_unsolicited_flow_reply_is_ignored(self):
        self.app.flow_stats(types.SimpleNamespace(msg=types.SimpleNamespace(
            datapath=self.app.dps[1],xid=999,flags=0,body=[])))
        self.assertFalse(self.app.flow_snapshots)
    def test_new_connection_cannot_use_previous_flow_snapshot(self):
        old=self.app.dps[1]
        self.app.flow_snapshots[1]=(mod.time.monotonic(),set(),old)
        self.app.dps[1]=Datapath(1)
        _,fresh=self.app.protected_edges(mod.time.monotonic())
        self.assertFalse(fresh)
    def test_new_connection_discards_old_port_metadata(self):
        dp=Datapath(1)
        event=types.SimpleNamespace(msg=types.SimpleNamespace(datapath=dp))
        self.app.features(event)
        self.assertFalse(any(k[0]==1 for k in self.app.desc))

if __name__=='__main__':unittest.main()
