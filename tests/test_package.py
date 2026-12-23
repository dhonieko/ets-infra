import copy
import importlib.util
import json
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from build_project import make_project
from validate_project import validate
from analyze_qos import analyze
spec=importlib.util.spec_from_file_location('node_init',ROOT/'images/common/node_init.py')
startup=importlib.util.module_from_spec(spec);spec.loader.exec_module(startup)

class PackageTests(unittest.TestCase):
    def setUp(self):self.p=make_project();self.cfg=json.loads((ROOT/'implementation/config/topology.json').read_text())
    def test_valid_project(self):self.assertTrue(all(x['passed'] for x in validate(self.p)))
    def test_duplicate_port_rejected(self):
        self.p['topology']['links'][1]['nodes'][0]=copy.deepcopy(self.p['topology']['links'][0]['nodes'][0])
        with self.assertRaises(AssertionError):validate(self.p)
    def test_wrong_data_port_rejected(self):
        self.p['topology']['links'][-1]['nodes'][0]['adapter_number']=0
        with self.assertRaises(AssertionError):validate(self.p)
    def test_startup_for_all_nodes(self):
        for role,nums in [('controller',[0]),('ovs',range(1,6)),('host',range(1,5))]:
            for n in nums:
                commands,interfaces=startup.commands(role,n,self.cfg)
                self.assertIn('eth0',interfaces)
                self.assertTrue(any('192.168.56.' in arg for cmd in commands for arg in cmd))
    def test_management_never_added_to_bridge(self):
        for n in range(1,6):
            cmds,_=startup.commands('ovs',n,self.cfg)
            self.assertFalse(any('add-port' in c and 'eth0' in c for c in cmds))
    def test_ovs_dpid_and_ofport_requests(self):
        for n in range(1,6):
            cmds,ifs=startup.commands('ovs',n,self.cfg)
            self.assertTrue(any('other-config:datapath-id=%016x'%n in c for c in cmds))
            for iface in ifs[1:]:self.assertTrue(any('ofport_request='+iface[3:] in c for c in cmds))
    def test_host_addresses_match_controller_registry(self):
        for h in self.cfg['hosts']:
            cmds,_=startup.commands('host',int(h['name'][1:]),self.cfg)
            self.assertTrue(any(h['ip']+'/24' in c for c in cmds));self.assertTrue(any(h['mac'] in c for c in cmds))
    def test_invalid_role_rejected(self):
        with self.assertRaises(ValueError):startup.commands('bad',0,self.cfg)
    def test_invalid_ovs_rejected(self):
        with self.assertRaises(ValueError):startup.commands('ovs',6,self.cfg)
    def test_qos_parser_synthetic_fixture(self):
        fixture={'start':{'test_start':{'protocol':'UDP'}},'end':{'sum':{'bytes':1250000,'bits_per_second':1000000,'sender':False,'lost_percent':1,'jitter_ms':.5}}}
        ping='time=2.0 ms\ntime=4.0 ms\n10 packets transmitted, 9 received, 10% packet loss'
        out=analyze(json.dumps(fixture),ping)
        self.assertEqual(out['receiver_throughput_mbps'],1);self.assertEqual(out['rtt_mean_ms'],3)
        self.assertEqual(out['icmp_loss_percent'],10);self.assertEqual(out['receiver_udp_loss_percent'],1)
    def test_iperf_error_rejected(self):
        with self.assertRaises(ValueError):analyze('{"error":"no server"}','')
    def test_compute_id_propagates(self):
        p=make_project('compute-test');self.assertTrue(all(n['compute_id']=='compute-test' for n in p['topology']['nodes']))

    def test_hybrid_images_and_project_selectors_match(self):
        project=self.p
        for node in project['topology']['nodes']:
            if node['node_type']!='docker':continue
            self.assertTrue(node['properties']['image'].endswith(':0.5'))
            env=node['properties']['environment']
            self.assertIn('SDN_PROJECT_ID='+project['project_id'],env)
            self.assertIn('SDN_LAB_ID=energy-sdn-v05',env)
        self.assertIn('energy-sdn-v05',(ROOT/'tools/docker_lab.py').read_text())
        self.assertTrue((ROOT/'implementation/controller/m2.py').is_file())

if __name__=='__main__':unittest.main()
