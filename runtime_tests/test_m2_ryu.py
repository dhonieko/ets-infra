"""Real Ryu parser/packets with recording datapaths; no network or OVS claimed."""
import csv
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import patch
os.environ['EVENTLET_NO_GREENDNS'] = 'yes'
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'implementation/controller'))
from ryu.lib import hub
from ryu.lib.packet import packet, ethernet, ipv4, udp
from ryu.ofproto import ofproto_v1_3 as ofp, ofproto_v1_3_parser as parser
from m2 import M2, COOKIE


class Datapath:
    def __init__(self, node):
        self.id, self.ofproto, self.ofproto_parser = node, ofp, parser
        self.sent, self.xid = [], 100
    def set_xid(self, msg):
        self.xid += 1
        msg.xid = self.xid
    def send_msg(self, msg):
        self.sent.append(msg)


class RyuTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, SDN_CONFIG=str(ROOT/'implementation/config/topology.json'), SDN_LOGDIR=self.tmp.name, SDN_ACTUATE='1')
        self.env.start()
        with patch.object(hub, 'spawn', lambda *a, **k: None):
            self.app = M2()
        self.app.dps = {n: Datapath(n) for n in range(1, 6)}
        for e in self.app.cfg['links']:
            for n, port in [(e['a'], e['a_port']), (e['b'], e['b_port'])]:
                desc = types.SimpleNamespace(port_no=port, config=0, state=0, hw_addr='02:aa:00:00:%02x:%02x' % (n, port))
                self.app.update_port(self.app.dps[n], desc)
                self.app.samples[(n, port)] = dict(time=time.monotonic(), tx_bps=0, idle=True)
        for h in self.app.cfg['hosts']:
            self.app.live[(h['switch'], h['port'])] = True
        for dp in self.app.dps.values():
            dp.sent.clear()

    def tearDown(self):
        for f in self.app.files:
            f.close()
        self.env.stop()
        self.tmp.cleanup()

    def inject(self, sport):
        pkt = packet.Packet()
        pkt.add_protocol(ethernet.ethernet(src='02:00:00:00:00:01', dst='02:00:00:00:00:03', ethertype=0x0800))
        pkt.add_protocol(ipv4.ipv4(src='10.0.0.1', dst='10.0.0.3', proto=17))
        pkt.add_protocol(udp.udp(src_port=sport, dst_port=5201))
        pkt.add_protocol(b'hello hybrid')
        pkt.serialize()
        self.app.packet_in(types.SimpleNamespace(msg=types.SimpleNamespace(
            datapath=self.app.dps[1], match={'in_port': 1}, data=pkt.data)))

    def finish(self):
        for item in list(self.app.pending.values()):
            for n, xid in list(item['waiting']):
                self.app.barrier(types.SimpleNamespace(msg=types.SimpleNamespace(datapath=self.app.dps[n], xid=xid)))

    def rows(self):
        with (Path(self.tmp.name)/'hybrid.csv').open() as f:
            return list(csv.DictReader(f))

    def test_first_udp_flow_seeds_then_second_uses_aco(self):
        self.inject(10001)
        self.assertEqual(self.rows()[-1]['stage'], 'SELECT_DIJKSTRA_SEED')
        self.finish()
        self.inject(10002)
        self.assertEqual(self.rows()[-1]['stage'], 'SELECT_ACO')
        self.finish()
        self.assertFalse(self.app.pending)
        self.assertEqual(len(self.app.affinity), 2)

    def test_no_packet_release_before_all_barriers(self):
        self.inject(10001)
        self.assertFalse(any(isinstance(m, parser.OFPPacketOut) for d in self.app.dps.values() for m in d.sent))
        self.finish()
        outs = [m for d in self.app.dps.values() for m in d.sent if isinstance(m, parser.OFPPacketOut)]
        self.assertEqual(len(outs), 1)
        self.assertEqual(outs[0].actions[0].port, 3)

    def test_actual_flow_matches_and_serialized_messages(self):
        self.inject(10001)
        mods = [m for d in self.app.dps.values() for m in d.sent if isinstance(m, parser.OFPFlowMod)]
        self.assertEqual(len(mods), 3)
        for m in mods:
            self.assertEqual(m.match['udp_src'], 10001)
            self.assertEqual(m.match['udp_dst'], 5201)
            m.serialize()
            self.assertGreater(len(m.buf), 8)

    def test_same_flow_reuses_path_under_congestion(self):
        self.inject(10001)
        first = next(iter(self.app.affinity.values()))['path']
        self.finish()
        for row in self.app.samples.values():
            row['tx_bps'] = 95e6
        self.inject(10001)
        self.assertEqual(self.rows()[-1]['stage'], 'SELECT_FLOW_AFFINITY')
        self.assertEqual(next(iter(self.app.affinity.values()))['path'], first)

    def test_new_flow_avoids_saturated_seed_path(self):
        self.inject(10001)
        self.finish()
        for k in [(1, 3), (2, 1), (2, 2), (4, 3)]:
            self.app.samples[k]['tx_bps'] = 95e6
        self.inject(10002)
        self.assertNotIn('2', self.rows()[-1]['path'].split('-'))

    def test_missing_telemetry_never_installs(self):
        self.app.samples.clear()
        self.inject(10001)
        self.assertFalse(self.app.pending)
        self.assertFalse(self.app.affinity)

    def test_reward_only_after_confirmation(self):
        self.inject(10001)
        before = self.app.engine.tau[(1, 4)]['L1']
        self.finish()
        self.assertGreater(self.app.engine.tau[(1, 4)]['L1'], before)

    def test_live_flow_affinity_survives_35_seconds(self):
        self.inject(10001)
        key, entry = next(iter(self.app.affinity.items()))
        entry['installed'] = time.monotonic()-40
        now = time.monotonic()
        for n in entry['path']:
            self.app.cookie_snapshots[n] = (now, {COOKIE | entry['serial']}, self.app.dps[n])
        self.app.expire_affinity(now)
        self.assertIn(key, self.app.affinity)

    def test_confirmed_expired_flow_is_removed(self):
        self.inject(10001)
        entry = next(iter(self.app.affinity.values()))
        entry['installed'] = time.monotonic()-40
        now = time.monotonic()
        for n in entry['path']:
            self.app.cookie_snapshots[n] = (now, set(), self.app.dps[n])
        self.app.expire_affinity(now)
        self.assertFalse(self.app.affinity)

    def test_external_failure_resets_affinity_and_seed(self):
        self.inject(10001)
        self.app.invalidate('test external failure')
        self.assertFalse(self.app.affinity)
        self.assertFalse(self.app.engine.seeded)

    def test_shadow_never_sends_portmod(self):
        self.app.actuate = False
        self.app.command(['L3'], False, 'test shadow')
        self.assertFalse(any(isinstance(m, parser.OFPPortMod) for d in self.app.dps.values() for m in d.sent))

    def test_maintenance_logs_pheromone(self):
        self.inject(10001)
        self.finish()
        self.app.poll_extra()
        rows = (Path(self.tmp.name)/'pheromone.jsonl').read_text().splitlines()
        self.assertIn('1-4', json.loads(rows[-1])['pairs'])

    def test_dijkstra_ablation_never_uses_ants(self):
        self.app.routing = 'dijkstra'
        self.inject(10001)
        self.finish()
        self.inject(10002)
        self.finish()
        self.assertTrue(all(r['stage'].endswith('DIJKSTRA_ONLY') for r in self.rows()))
        self.assertFalse(self.app.engine.tau)

    def test_stale_cookie_snapshot_cannot_expire_affinity(self):
        self.inject(10001)
        entry = next(iter(self.app.affinity.values()))
        now = time.monotonic()
        entry['installed'] = now-40
        for n in entry['path']:
            self.app.cookie_snapshots[n] = (now-20, set(), self.app.dps[n])
        self.app.expire_affinity(now)
        self.assertTrue(self.app.affinity)

if __name__ == '__main__':
    unittest.main()
