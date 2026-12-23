"""M1 prototype: energy Dijkstra + conservative unused-link sleep/wake.
Default shadow mode. SDN_ACTUATE=1 enables PortMod on configured core ports only.
No chassis shutdown, bandwidth reservation or migration of established flows.
"""
import csv
import os
import time
from pathlib import Path
from ryu.controller import ofp_event
from ryu.controller.handler import CONFIG_DISPATCHER, MAIN_DISPATCHER, set_ev_cls
from m0 import M0, COOKIE, MASK
from core import tx_rate
from energy_core import IdlePolicy, ends, edge_ids_for_path, energy_path, modeled_power


class M1(M0):
    def __init__(self, *args, **kwargs):
        self.desc, self.desc_seen, self.samples, self.sample_previous = {}, {}, {}, {}
        self.flow_requests, self.flow_parts, self.flow_snapshots = {}, {}, {}
        self.install_pins = {}
        self.actuate = os.environ.get('SDN_ACTUATE', '0') == '1'
        self.last_shadow = None
        self.energy_j, self.all_active_j, self.transition_j = 0.0, 0.0, 0.0
        self.energy_time = time.monotonic()
        self.faulted = False
        super(M1, self).__init__(*args, **kwargs)
        self.policy = IdlePolicy(self.cfg, self.energy_time)
        self.by_id = {e['id']: e for e in self.cfg['links']}
        self.port_edge = {port: e['id'] for e in self.cfg['links'] for port in ends(e)}
        for name, fields in {
            'energy': ['unix_s', 'mode', 'modeled_power_w', 'modeled_operating_j',
                       'modeled_transition_j', 'modeled_total_j', 'all_active_reference_j',
                       'states', 'unknown_core_ports'],
            'decisions': ['unix_s', 'mode', 'action', 'links', 'reason']}.items():
            f = (Path(os.environ['SDN_LOGDIR']) / (name + '.csv')).open('w', newline='')
            self.files.append(f)
            self.writers[name] = csv.writer(f)
            self.writers[name].writerow(fields)
        self.record('events', ['M1_start', 'actuate=%s illustrative_power=%s' %
                    (self.actuate, self.cfg['energy']['illustrative_only'])])

    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def features(self, ev):
        self.advance_energy()
        for key in list(self.desc):
            if key[0] == ev.msg.datapath.id:
                self.desc.pop(key, None)
                self.desc_seen.pop(key, None)
                self.samples.pop(key, None)
                self.sample_previous.pop(key, None)
        self.flow_snapshots.pop(ev.msg.datapath.id, None)
        super(M1, self).features(ev)

    def mode(self):
        return 'fault_disabled' if self.faulted else ('actuate' if self.actuate else 'shadow')

    def advance_energy(self):
        now = time.monotonic()
        known_down = {key for key, desc in self.desc.items()
                      if key[0] in self.dps and desc.config & self.dps[key[0]].ofproto.OFPPC_PORT_DOWN
                      and now - self.desc_seen.get(key, 0) <= self.cfg['energy']['stats_max_age_seconds']}
        dt = max(0.0, now - self.energy_time)
        power = modeled_power(self.cfg, known_down)
        self.energy_j += power * dt
        self.all_active_j += modeled_power(self.cfg, set()) * dt
        self.energy_time = now
        return power

    def update_port(self, dp, desc, removed=False):
        if self.dps.get(dp.id) is not dp:
            return
        self.advance_energy()
        key = (dp.id, desc.port_no)
        self.desc[key] = desc
        self.desc_seen[key] = time.monotonic()
        if removed:
            self.desc.pop(key, None)
            self.desc_seen.pop(key, None)
        up = not (removed or desc.config & dp.ofproto.OFPPC_PORT_DOWN or
                  desc.state & dp.ofproto.OFPPS_LINK_DOWN)
        old = self.live.get(key)
        self.live[key] = up
        managed = False
        if key in self.port_edge:
            item = self.policy.links[self.port_edge[key]]
            managed = item['owned'] and item['state'] in ('SLEEPING', 'SLEEP', 'WAKING')
        if old != up:
            self.previous.pop(key, None)
            self.sample_previous.pop(key, None)
            self.samples.pop(key, None)
            self.record('events', ['port', '%s:%s up=%s managed=%s' % (dp.id, desc.port_no, up, managed)])
            # Sleep is only permitted on unreferenced links. Existing flows need
            # not be flushed for that expected status event.
            if not managed:
                self.invalidate('external or initial port event %s:%s' % key)
        self.sync_health()

    def sync_health(self):
        now = time.monotonic()
        age = self.cfg['energy']['stats_max_age_seconds']
        for e in self.cfg['links']:
            keys = ends(e)
            known = all(k in self.desc and k[0] in self.dps and
                        now - self.desc_seen.get(k, 0) <= age for k in keys)
            up = known and all(self.live.get(k, False) for k in keys)
            down = known and all(self.desc[k].config & self.dps[k[0]].ofproto.OFPPC_PORT_DOWN for k in keys)
            if self.policy.observe(e['id'], up, down, known, now):
                self.record('events', ['link_state', '%s=%s' % (e['id'], self.policy.links[e['id']]['state'])])

    def telemetry(self):
        out = {}
        for e in self.cfg['links']:
            rows = [self.samples.get(key) for key in ends(e)]
            if all(row is not None for row in rows):
                out[e['id']] = dict(time=min(row['time'] for row in rows),
                    idle=all(row['idle'] for row in rows),
                    util=max(row['tx_bps'] / (e['capacity_mbps'] * 1e6) for row in rows))
        return out

    def select_path(self, src, dst, for_arp=False):
        self.sync_health()
        data = self.telemetry()
        now = time.monotonic()
        util = {key: row['util'] for key, row in data.items()
                if now - row['time'] <= self.cfg['energy']['stats_max_age_seconds']}
        path = energy_path(self.cfg, src, dst, set(self.dps), self.policy.states(), util, for_arp=for_arp)
        if path is not None:
            return path
        planned = energy_path(self.cfg, src, dst, set(self.dps), self.policy.states(), util,
                              allow_sleep=True, for_arp=for_arp)
        if planned and not self.faulted:
            ids = [key for key in edge_ids_for_path(self.cfg, planned)
                   if self.policy.links[key]['state'] == 'SLEEP']
            if ids:
                self.command(ids, True, 'packet needs a currently sleeping path')
        # Caller discards first packet while waking; retransmit triggers re-evaluation.
        return None

    def route_installed(self, serial, path, source, target):
        expiry = time.monotonic() + 30 + self.cfg['energy']['flow_max_age_seconds']
        self.install_pins[serial] = (set(edge_ids_for_path(self.cfg, path)), expiry)

    def protected_edges(self, now):
        protected = set()
        for ids, expiry in list(self.install_pins.values()):
            if now < expiry:
                protected.update(ids)
        self.install_pins = {k: v for k, v in self.install_pins.items() if now < v[1]}
        expected = {e[end] for e in self.cfg['links'] for end in ('a', 'b')}
        fresh = expected <= set(self.dps)
        for node in expected:
            sample = self.flow_snapshots.get(node)
            if not sample or now - sample[0] > self.cfg['energy']['flow_max_age_seconds']:
                fresh = False
            elif sample[2] is not self.dps.get(node):
                fresh = False
            else:
                protected.update(sample[1])
        return protected, fresh

    def command(self, ids, wake, reason):
        self.record('decisions', [self.mode(), 'wake' if wake else 'sleep', ','.join(ids), reason])
        if not self.actuate or (self.faulted and not wake):
            return
        now = time.monotonic()
        for key in ids:
            edge = self.by_id[key]
            if not all(port in self.desc and port[0] in self.dps for port in ends(edge)):
                self.fail_open('missing port metadata for ' + key)
                return
            if not self.policy.request(key, wake, now):
                continue
            self.transition_j += self.cfg['energy']['transition_j_per_link']
            for node, port in ends(edge):
                dp = self.dps[node]
                p, o = dp.ofproto_parser, dp.ofproto
                dp.send_msg(p.OFPPortMod(datapath=dp, port_no=port,
                    hw_addr=self.desc[(node, port)].hw_addr,
                    config=0 if wake else o.OFPPC_PORT_DOWN,
                    mask=o.OFPPC_PORT_DOWN, advertise=0))
                dp.send_msg(p.OFPPortDescStatsRequest(dp, 0))

    def fail_open(self, reason):
        if self.faulted:
            return
        self.faulted = True
        self.policy.disabled = True
        self.record('events', ['energy_control_disabled', reason])
        # Best effort recovery: restore only core links this session owns.
        # External/manual down ports are never automatically re-enabled.
        for key, item in self.policy.links.items():
            if item['owned']:
                item['state'] = 'FAILED'
                self.command([key], True, 'best effort restoration after control error')

    def poll_extra(self):
        if not hasattr(self, 'policy'):
            return
        now = time.monotonic()
        self.sync_health()
        for key in self.policy.timed_out(now):
            self.fail_open('transition timeout on ' + key)
        protected, fresh = self.protected_edges(now)
        telemetry = self.telemetry()
        sleep_id = self.policy.choose_sleep(telemetry, protected, fresh, bool(self.pending), now)
        # On repeated high samples, wake the minimum modeled-cost sleeping path
        # between host attachment switches. Established flows are not migrated.
        if not self.faulted and self.policy.congested(telemetry, now):
            sleep_id = None  # Keep spare capacity while sustained congestion persists.
            host_switches = sorted({h['switch'] for h in self.cfg['hosts']})
            if len(host_switches) == 2 and not any(x['state'] == 'WAKING' for x in self.policy.links.values()):
                util = {key: row['util'] for key, row in telemetry.items()}
                # Temporarily exclude congested active links for spare-path planning.
                states = self.policy.states()
                for key, row in telemetry.items():
                    if row['util'] > self.cfg['energy']['wake_threshold'] and states[key] == 'ACTIVE':
                        states[key] = 'BUSY'
                path = energy_path(self.cfg, host_switches[0], host_switches[1], set(self.dps),
                                   states, util, allow_sleep=True)
                if path:
                    wake_ids = [key for key in edge_ids_for_path(self.cfg, path)
                                if self.policy.links[key]['state'] == 'SLEEP']
                    if wake_ids:
                        self.command(wake_ids, True, 'sustained utilization above wake threshold')
                        sleep_id = None
        if sleep_id:
            if self.actuate or self.last_shadow != sleep_id:
                self.command([sleep_id], False, 'no flow references, idle hold, connectivity and break-even passed')
            self.last_shadow = sleep_id
        for dp in list(self.dps.values()):
            p, o = dp.ofproto_parser, dp.ofproto
            dp.send_msg(p.OFPPortDescStatsRequest(dp, 0))
            req = p.OFPFlowStatsRequest(dp, 0, o.OFPTT_ALL, o.OFPP_ANY, o.OFPG_ANY, 0, 0, p.OFPMatch())
            dp.set_xid(req)
            self.flow_requests[(dp.id, req.xid)] = (now, dp)
            dp.send_msg(req)
        for key, (sent, _) in list(self.flow_requests.items()):
            if now - sent > self.cfg['energy']['flow_max_age_seconds']:
                self.flow_requests.pop(key, None)
                self.flow_parts.pop(key, None)
        power = self.advance_energy()
        states = ';'.join('%s:%s' % (k, v) for k, v in sorted(self.policy.states().items()))
        unknown = sum(key not in self.desc or key[0] not in self.dps or
                      now - self.desc_seen.get(key, 0) > self.cfg['energy']['stats_max_age_seconds']
                      for key in self.port_edge)
        self.record('energy', [self.mode(), power, self.energy_j, self.transition_j,
            self.energy_j + self.transition_j, self.all_active_j, states, unknown])

    @set_ev_cls(ofp_event.EventOFPFlowStatsReply, MAIN_DISPATCHER)
    def flow_stats(self, ev):
        msg, dp = ev.msg, ev.msg.datapath
        key = (dp.id, msg.xid)
        request = self.flow_requests.get(key)
        if not request or request[1] is not dp or self.dps.get(dp.id) is not dp:
            return
        refs = self.flow_parts.setdefault(key, set())
        for stat in msg.body:
            if stat.priority == 0:
                continue
            inp = stat.match.get('in_port')
            if (dp.id, inp) in self.port_edge:
                refs.add(self.port_edge[(dp.id, inp)])
            for instruction in stat.instructions:
                for action in getattr(instruction, 'actions', []):
                    port = getattr(action, 'port', None)
                    if (dp.id, port) in self.port_edge:
                        refs.add(self.port_edge[(dp.id, port)])
                    elif hasattr(action, 'group_id') or port in (dp.ofproto.OFPP_NORMAL, dp.ofproto.OFPP_FLOOD, dp.ofproto.OFPP_ALL):
                        refs.update(self.by_id)  # Unknown forwarding semantics: never prune.
        if not msg.flags & dp.ofproto.OFPMPF_REPLY_MORE:
            sent, session = self.flow_requests.pop(key)
            self.flow_parts.pop(key, None)
            previous = self.flow_snapshots.get(dp.id)
            if not previous or sent >= previous[0] or previous[2] is not session:
                self.flow_snapshots[dp.id] = (sent, refs, session)

    @set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)
    def stats(self, ev):
        dp = ev.msg.datapath
        now = time.monotonic()
        if self.dps.get(dp.id) is not dp:
            return
        for stat in ev.msg.body:
            key = (dp.id, stat.port_no)
            current = (stat.duration_sec + stat.duration_nsec / 1e9, stat.tx_bytes, stat.rx_bytes)
            previous = self.sample_previous.get(key)
            rate = tx_rate(previous[:2] if previous else None, current[:2])
            if rate is not None and previous and current[2] >= previous[2]:
                self.samples[key] = dict(time=now, tx_bps=rate,
                    idle=current[1] == previous[1] and current[2] == previous[2])
            else:
                self.samples.pop(key, None)
            self.sample_previous[key] = current
        super(M1, self).stats(ev)

    @set_ev_cls(ofp_event.EventOFPErrorMsg, [CONFIG_DISPATCHER, MAIN_DISPATCHER])
    def error(self, ev):
        self.fail_open('OpenFlow error type=%s code=%s' % (ev.msg.type, ev.msg.code))
        super(M1, self).error(ev)
