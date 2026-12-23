"""M2: Dijkstra-seeded ACO for new flows, M1 conservative port control.

Retain a flow's chosen path until fresh flow snapshots prove its rules gone.
No per-packet balancing or forced migration of live flows. Static lab topology.
"""
import csv
import json
import os
import time
from pathlib import Path
from ryu.controller import ofp_event
from ryu.controller.handler import MAIN_DISPATCHER, set_ev_cls
from ryu.lib.packet import packet, ipv4, tcp, udp
from m1 import M1
from m0 import COOKIE
from aco_core import HybridACO
from energy_core import edge_ids_for_path


class M2(M1):
    def __init__(self, *args, **kwargs):
        self.affinity, self.commits = {}, {}
        self.cookie_parts, self.cookie_snapshots = {}, {}
        self.current_flow, self.choice = None, None
        super(M2, self).__init__(*args, **kwargs)
        self.routing = os.environ.get('SDN_M2_ROUTING', 'hybrid')
        if self.routing not in ('hybrid', 'dijkstra'):
            raise ValueError('SDN_M2_ROUTING must be hybrid or dijkstra')
        if 'SDN_ACO_SEED' in os.environ:
            self.cfg['aco']['seed'] = int(os.environ['SDN_ACO_SEED'])
        self.engine = HybridACO(self.cfg)
        f = (Path(os.environ['SDN_LOGDIR']) / 'hybrid.csv').open('w', newline='')
        self.files.append(f)
        self.writers['hybrid'] = csv.writer(f)
        self.writers['hybrid'].writerow(['unix_s', 'serial', 'stage', 'src_switch', 'dst_switch', 'path', 'score', 'ants_success'])
        self.trail_file = (Path(os.environ['SDN_LOGDIR']) / 'pheromone.jsonl').open('w')
        self.files.append(self.trail_file)
        self.record('events', ['M2_start', json.dumps(self.cfg['aco'], sort_keys=True)])

    def invalidate(self, why):
        self.affinity.clear()
        self.commits.clear()
        self.cookie_parts.clear()
        self.cookie_snapshots.clear()
        # Preserve trails, but use Dijkstra to re-seed after topology invalidation.
        if hasattr(self, 'engine'):
            self.engine.seeded.clear()
        super(M2, self).invalidate(why)

    def fresh_utilization(self):
        now = time.monotonic()
        return {k: row['util'] for k, row in self.telemetry().items()
                if now - row['time'] <= self.cfg['energy']['stats_max_age_seconds']}

    def select_path(self, src, dst, for_arp=False):
        if for_arp:
            # ARP reachability is not a data-flow initialization/reward event.
            return super(M2, self).select_path(src, dst, True)
        self.sync_health()
        states = self.policy.states()
        cached = self.affinity.get(self.current_flow) if self.current_flow is not None else None
        if cached and all(states[k] == 'ACTIVE' for k in edge_ids_for_path(self.cfg, cached['path'])) and all(n in self.dps for n in cached['path']):
            self.choice = dict(path=cached['path'], stage='FLOW_AFFINITY', score=cached['score'], ants_success=0)
            return list(cached['path'])
        util = self.fresh_utilization()
        if self.routing == 'dijkstra':
            graph = self.engine.graph(set(self.dps), states, util)
            path = self.engine.dijkstra(graph, src, dst)
            self.choice = dict(path=path, stage='DIJKSTRA_ONLY',
                score=self.engine.score(graph, path), ants_success=0) if path else None
        else:
            self.choice = self.engine.choose(src, dst, set(self.dps), states, util)
        if self.choice:
            return self.choice['path']
        # Plan activation, never install on SLEEP/WAKING or failed links.
        graph = self.engine.graph(set(self.dps), states, util, allow_sleep=True)
        planned = self.engine.dijkstra(graph, src, dst)
        if planned and not self.faulted:
            ids = [k for k in edge_ids_for_path(self.cfg, planned) if states[k] == 'SLEEP']
            if ids:
                self.command(ids, True, 'M2 no eligible active path; wait for wake confirmation and fresh stats')
        return None

    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def packet_in(self, ev):
        pkt = packet.Packet(ev.msg.data)
        ip = pkt.get_protocol(ipv4.ipv4)
        seg = pkt.get_protocol(tcp.tcp) or pkt.get_protocol(udp.udp)
        self.current_flow = (ip.src, ip.dst, ip.proto, seg.src_port if seg else 0,
                             seg.dst_port if seg else 0) if ip else None
        self.choice = None
        try:
            super(M2, self).packet_in(ev)
        finally:
            self.current_flow, self.choice = None, None

    def route_installed(self, serial, path, source, target):
        super(M2, self).route_installed(serial, path, source, target)
        choice = dict(self.choice or dict(path=path, stage='UNKNOWN', score=0, ants_success=0))
        pair = (source['switch'], target['switch'])
        if self.current_flow is not None:
            self.affinity[self.current_flow] = dict(path=list(path), serial=serial,
                installed=time.monotonic(), score=choice['score'])
        self.commits[serial] = (pair, choice)
        self.record('hybrid', [serial, 'SELECT_' + choice['stage'], pair[0], pair[1],
                    '-'.join(map(str, path)), choice['score'], choice['ants_success']])

    @set_ev_cls(ofp_event.EventOFPBarrierReply, MAIN_DISPATCHER)
    def barrier(self, ev):
        before = set(self.pending)
        super(M2, self).barrier(ev)
        for serial in before - set(self.pending):
            item = self.commits.pop(serial, None)
            if item is None:
                continue
            pair, choice = item
            if choice['stage'] not in ('LOCAL', 'FLOW_AFFINITY', 'DIJKSTRA_ONLY'):
                self.engine.deposit(pair, choice['path'], self.cfg['aco']['q'] / max(choice['score'], 1e-9))
            self.record('hybrid', [serial, 'COMMITTED_' + choice['stage'], pair[0], pair[1],
                '-'.join(map(str, choice['path'])), choice['score'], choice['ants_success']])

    @set_ev_cls(ofp_event.EventOFPFlowStatsReply, MAIN_DISPATCHER)
    def flow_stats(self, ev):
        msg, dp = ev.msg, ev.msg.datapath
        key = (dp.id, msg.xid)
        request = self.flow_requests.get(key)
        if request and request[1] is dp and self.dps.get(dp.id) is dp:
            cookies = self.cookie_parts.setdefault(key, set())
            cookies.update(s.cookie for s in msg.body if s.priority > 0)
            if not msg.flags & dp.ofproto.OFPMPF_REPLY_MORE:
                old = self.cookie_snapshots.get(dp.id)
                if not old or request[0] >= old[0] or old[2] is not dp:
                    self.cookie_snapshots[dp.id] = (request[0], set(cookies), dp)
                self.cookie_parts.pop(key, None)
        super(M2, self).flow_stats(ev)

    def expire_affinity(self, now):
        for key, entry in list(self.affinity.items()):
            # No time-only eviction: a continuously active flow can outlive 30s.
            rows = [self.cookie_snapshots.get(n) for n in entry['path']]
            fresh = all(row and row[0] > entry['installed'] and
                now - row[0] <= self.cfg['energy']['flow_max_age_seconds'] and
                row[2] is self.dps.get(n) for row, n in zip(rows, entry['path']))
            if fresh and now - entry['installed'] > 35 and all((COOKIE | entry['serial']) not in row[1] for row in rows):
                self.affinity.pop(key, None)

    def poll_extra(self):
        super(M2, self).poll_extra()
        if not hasattr(self, 'engine'):
            return
        now = time.monotonic()
        self.expire_affinity(now)
        self.commits = {k: v for k, v in self.commits.items() if k in self.pending}
        self.cookie_parts = {k: v for k, v in self.cookie_parts.items() if k in self.flow_requests}
        self.engine.evaporate()
        self.trail_file.write(json.dumps({'unix_s': time.time(), 'pairs': {
            '%s-%s' % pair: tau for pair, tau in self.engine.tau.items()}}) + '\n')
        self.trail_file.flush()
