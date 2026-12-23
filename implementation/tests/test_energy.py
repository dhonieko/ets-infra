import copy
import json
import sys
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'controller'))
from energy_core import IdlePolicy, energy_path, modeled_power, connected_hosts, ends, validate_energy


class EnergyTests(unittest.TestCase):
    def setUp(self):
        self.c = json.loads((ROOT / 'config/topology.json').read_text())
        self.p = IdlePolicy(self.c, 0)
        for key in self.p.links:
            self.p.observe(key, True, False, True, 0)
    def telemetry(self, now, idle=True, util=0):
        return {key: dict(time=now, idle=idle, util=util) for key in self.p.links}
    def choose(self, now, protected=None, **kw):
        return self.p.choose_sleep(self.telemetry(now), protected or set(), kw.get('fresh', True), kw.get('pending', False), now)
    def test_energy_path_active_tie(self):
        self.assertEqual(energy_path(self.c, 1, 4, {1,2,3,4,5}, self.p.states(), {}), [1,2,4])
    def test_load_penalty_prefers_less_used(self):
        self.assertEqual(energy_path(self.c, 1, 4, {1,2,3,4,5}, self.p.states(), {'L1':.8, 'L2':.8}), [1,3,4])
    def test_sleep_never_used_before_wake_confirmation(self):
        self.p.request('L1', False, 20)
        path = energy_path(self.c, 1, 4, {1,2,3,4,5}, self.p.states(), {})
        self.assertEqual(path, [1,3,4])
    def test_physical_failure_never_wake_candidate(self):
        for key in self.p.links:
            self.p.observe(key, False, False, True, 20)
        self.assertIsNone(energy_path(self.c, 1, 4, {1,2,3,4,5}, self.p.states(), {}, True))
    def test_state_machine_requires_both_confirmations(self):
        self.assertTrue(self.p.request('L3', False, 20))
        self.p.observe('L3', False, False, True, 21)
        self.assertEqual(self.p.states()['L3'], 'SLEEPING')
        self.p.observe('L3', False, True, True, 22)
        self.assertEqual(self.p.states()['L3'], 'SLEEP')
        self.assertTrue(self.p.request('L3', True, 23))
        self.p.observe('L3', False, False, True, 24)
        self.assertEqual(self.p.states()['L3'], 'WAKING')
        self.p.observe('L3', True, False, True, 25)
        self.assertEqual(self.p.states()['L3'], 'ACTIVE')
    def test_idle_hold(self):
        self.assertIsNone(self.choose(20))
        self.assertIsNone(self.choose(64))
        self.assertEqual(self.choose(65), 'L1')
    def test_protect_all_rule_references(self):
        protected=set(self.p.links)
        self.assertIsNone(self.choose(20, protected))
        self.assertIsNone(self.choose(100, protected))
    def test_stale_flow_snapshot_blocks_sleep(self):
        self.choose(20)
        self.assertIsNone(self.choose(100, fresh=False))
    def test_pending_first_packet_blocks_sleep(self):
        self.choose(20)
        self.assertIsNone(self.choose(100, pending=True))
    def test_stale_port_stats_block_sleep(self):
        t=self.telemetry(20)
        self.p.choose_sleep(t,set(),True,False,20)
        self.assertIsNone(self.p.choose_sleep(t,set(),True,False,100))
    def test_new_traffic_resets_idle_hold(self):
        self.choose(20)
        self.p.choose_sleep(self.telemetry(60,idle=False),set(),True,False,60)
        self.assertIsNone(self.choose(65))
    def test_never_disconnect_host_switches(self):
        for key in ('L3','L4','L5','L6'):
            self.p.request(key,False,20)
            self.p.observe(key,False,True,True,21)
        self.assertIsNone(self.choose(40))
        self.assertIsNone(self.choose(100))
        self.assertTrue(connected_hosts(self.c, {'L1','L2'}))
        self.assertFalse(connected_hosts(self.c, {'L1'}))
    def test_high_samples_must_be_distinct(self):
        t=self.telemetry(20,False,.8)
        for _ in range(10): self.assertFalse(self.p.congested(t,20))
        self.assertFalse(self.p.congested(self.telemetry(22,False,.8),22))
        self.assertTrue(self.p.congested(self.telemetry(24,False,.8),24))
    def test_low_sample_resets_high_counter(self):
        self.p.congested(self.telemetry(20,False,.8),20)
        self.p.congested(self.telemetry(22,False,.1),22)
        self.assertFalse(self.p.congested(self.telemetry(24,False,.8),24))
    def test_owned_sleep_recovers_after_descriptor_gap(self):
        self.p.request('L3', False, 20)
        self.p.observe('L3', False, True, True, 21)
        self.p.observe('L3', False, False, False, 22)
        self.assertEqual(self.p.states()['L3'], 'UNKNOWN')
        self.p.observe('L3', False, True, True, 23)
        self.assertEqual(self.p.states()['L3'], 'SLEEP')

    def test_timeout(self):
        self.p.request('L1',False,20)
        self.assertEqual(self.p.timed_out(29),['L1'])
    def test_disabled_no_sleep(self):
        self.p.disabled=True
        self.choose(20)
        self.assertIsNone(self.choose(100))
        self.assertFalse(self.p.request('L1',False,100))
    def test_external_admin_down_not_owned(self):
        self.p.observe('L1',False,True,True,20)
        self.assertEqual(self.p.states()['L1'],'FAILED')
        self.assertFalse(self.p.request('L1',True,21))
    def test_power_counts_both_endpoints_and_keeps_chassis(self):
        baseline=modeled_power(self.c,set())
        self.assertEqual(baseline,116)
        self.assertAlmostEqual(baseline-modeled_power(self.c,set(ends(self.c['links'][0]))),1.8)
    def test_not_profitable_no_sleep(self):
        self.c['energy']['transition_j_per_link']=1000
        self.choose(20)
        self.assertIsNone(self.choose(100))
    def test_bad_power_rejected(self):
        self.c['links'][0]['port_sleep_w']=2
        with self.assertRaises(ValueError): validate_energy(self.c)
    def test_no_parallel_edges_silent_ambiguity(self):
        e=copy.deepcopy(self.c['links'][0]);e['id']='extra'
        self.c['links'].append(e)
        with self.assertRaises(ValueError): validate_energy(self.c)
    def test_capacity_screen_not_admission_guarantee(self):
        u={key:.95 for key in self.p.links}
        self.assertIsNone(energy_path(self.c,1,4,{1,2,3,4,5},self.p.states(),u))
        self.assertIsNotNone(energy_path(self.c,1,4,{1,2,3,4,5},self.p.states(),u,for_arp=True))

if __name__=='__main__': unittest.main()
