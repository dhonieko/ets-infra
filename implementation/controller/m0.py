"""Static-topology IPv4 M0: hop shortest path, proxy ARP, no flooding.
Run from package root using scripts/run_controller.sh.
"""
import csv
import json
import os
import resource
import time
from pathlib import Path
from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import CONFIG_DISPATCHER, MAIN_DISPATCHER, DEAD_DISPATCHER, set_ev_cls
from ryu.ofproto import ofproto_v1_3
from ryu.lib import hub
from ryu.lib.packet import packet, ethernet, arp, ipv4, tcp, udp
from core import shortest_path, output_port, tx_rate, validate

COOKIE = 0xEA00000000000000
MASK = 0xFF00000000000000


class M0(app_manager.RyuApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *args, **kwargs):
        super(M0, self).__init__(*args, **kwargs)
        self.cfg = json.loads(Path(os.environ['SDN_CONFIG']).read_text())
        validate(self.cfg)
        self.hosts = {h['ip']: h for h in self.cfg['hosts']}
        self.dps, self.live, self.previous, self.pending = {}, {}, {}, {}
        self.serial = 0
        self.files = []
        logdir = Path(os.environ['SDN_LOGDIR'])
        logdir.mkdir(parents=True, exist_ok=True)
        self.writers = {}
        headers = {
            'ports': ['unix_s', 'dpid', 'port', 'tx_bytes', 'rx_bytes', 'tx_packets', 'rx_packets',
                      'rx_dropped', 'tx_dropped', 'rx_errors', 'tx_errors', 'tx_bps', 'capacity_bps', 'tx_utilization'],
            'routes': ['unix_s', 'src_ip', 'dst_ip', 'proto', 'src_port', 'dst_port', 'path', 'compute_ms'],
            'events': ['unix_s', 'event', 'detail'],
            'controller': ['unix_s', 'cpu_percent_one_core', 'rss_max_kib', 'connected_switches', 'pending_packets']}
        for name, fields in headers.items():
            f = (logdir / (name + '.csv')).open('w', newline='')
            self.files.append(f)
            writer = csv.writer(f)
            writer.writerow(fields)
            self.writers[name] = writer
        self.monitor_thread = hub.spawn(self.monitor)

    def record(self, name, row):
        self.writers[name].writerow([time.time()] + row)
        for f in self.files:
            f.flush()

    def select_path(self, src, dst, for_arp=False):
        return shortest_path(self.cfg, src, dst, set(self.dps), self.live)

    def route_installed(self, serial, path, source, target):
        pass

    def poll_extra(self):
        pass

    def add_rule(self, dp, match, actions, priority, cookie, idle=0):
        p, o = dp.ofproto_parser, dp.ofproto
        dp.send_msg(p.OFPFlowMod(datapath=dp, cookie=cookie, priority=priority,
            idle_timeout=idle, match=p.OFPMatch(**match), instructions=[
                p.OFPInstructionActions(o.OFPIT_APPLY_ACTIONS, actions)]))

    def invalidate(self, why):
        # M0 deliberately flushes all owned route rules on a topology change.
        # This is correctness-first recovery, not an optimized failover method.
        self.pending.clear()
        for dp in list(self.dps.values()):
            p, o = dp.ofproto_parser, dp.ofproto
            dp.send_msg(p.OFPFlowMod(datapath=dp, command=o.OFPFC_DELETE,
                cookie=COOKIE, cookie_mask=MASK, table_id=o.OFPTT_ALL,
                out_port=o.OFPP_ANY, out_group=o.OFPG_ANY, match=p.OFPMatch()))
        self.record('events', ['invalidate', why])

    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def features(self, ev):
        dp = ev.msg.datapath
        self.dps[dp.id] = dp
        for key in list(self.live):
            if key[0] == dp.id:
                self.live.pop(key)
                self.previous.pop(key, None)
        self.invalidate('switch connect %s' % dp.id)
        p, o = dp.ofproto_parser, dp.ofproto
        self.add_rule(dp, {}, [p.OFPActionOutput(o.OFPP_CONTROLLER, o.OFPCML_NO_BUFFER)], 0, 0)
        # Suppress IPv6 and LLDP; topology is explicitly configured, no discovery.
        for ethertype in (0x86dd, 0x88cc):
            self.add_rule(dp, {'eth_type': ethertype}, [], 100, 0)
        dp.send_msg(p.OFPPortDescStatsRequest(dp, 0))

    @set_ev_cls(ofp_event.EventOFPStateChange, DEAD_DISPATCHER)
    def disconnect(self, ev):
        if self.dps.get(ev.datapath.id) is ev.datapath:
            self.dps.pop(ev.datapath.id)
            for key in list(self.live):
                if key[0] == ev.datapath.id:
                    self.live.pop(key)
                    self.previous.pop(key, None)
            self.invalidate('switch disconnect %s' % ev.datapath.id)

    def update_port(self, dp, desc, removed=False):
        key = (dp.id, desc.port_no)
        up = not (removed or desc.config & dp.ofproto.OFPPC_PORT_DOWN or
                  desc.state & dp.ofproto.OFPPS_LINK_DOWN)
        old = self.live.get(key)
        self.live[key] = up
        if old != up:
            self.previous.pop(key, None)
            self.invalidate('port %s:%s up=%s' % (dp.id, desc.port_no, up))

    @set_ev_cls(ofp_event.EventOFPPortDescStatsReply, MAIN_DISPATCHER)
    def description(self, ev):
        for desc in ev.msg.body:
            self.update_port(ev.msg.datapath, desc)

    @set_ev_cls(ofp_event.EventOFPPortStatus, MAIN_DISPATCHER)
    def port_status(self, ev):
        self.update_port(ev.msg.datapath, ev.msg.desc,
                         ev.msg.reason == ev.msg.datapath.ofproto.OFPPR_DELETE)

    def send_packet(self, dp, in_port, out_port, data):
        p, o = dp.ofproto_parser, dp.ofproto
        dp.send_msg(p.OFPPacketOut(datapath=dp, buffer_id=o.OFP_NO_BUFFER,
            in_port=in_port, actions=[p.OFPActionOutput(out_port)], data=data))

    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def packet_in(self, ev):
        msg, dp = ev.msg, ev.msg.datapath
        inp = msg.match['in_port']
        pkt = packet.Packet(msg.data)
        eth = pkt.get_protocol(ethernet.ethernet)
        if not eth:
            return
        a = pkt.get_protocol(arp.arp)
        if a and a.opcode == arp.ARP_REQUEST:
            source, target = self.hosts.get(a.src_ip), self.hosts.get(a.dst_ip)
            if not source or not target or (source['switch'], source['port'], source['mac']) != (dp.id, inp, eth.src):
                return
            if self.select_path(source['switch'], target['switch'], for_arp=True) is None:
                return
            if not self.live.get((target['switch'], target['port']), False):
                return
            reply = packet.Packet()
            reply.add_protocol(ethernet.ethernet(dst=eth.src, src=target['mac'], ethertype=0x0806))
            reply.add_protocol(arp.arp(opcode=arp.ARP_REPLY, src_mac=target['mac'], src_ip=target['ip'],
                                     dst_mac=source['mac'], dst_ip=source['ip']))
            reply.serialize()
            self.send_packet(dp, dp.ofproto.OFPP_CONTROLLER, inp, reply.data)
            return
        ip = pkt.get_protocol(ipv4.ipv4)
        if not ip or ip.offset or ip.flags & 1:
            return  # Fragmented IPv4 is outside this M0 profile.
        source, target = self.hosts.get(ip.src), self.hosts.get(ip.dst)
        if not source or not target or eth.src != source['mac'] or eth.dst != target['mac']:
            return
        # Only ingress access ports may trigger routing. Never learn transit as host.
        if (dp.id, inp) != (source['switch'], source['port']):
            return
        if not self.live.get((source['switch'], source['port']), False) or not self.live.get((target['switch'], target['port']), False):
            return
        start = time.perf_counter()
        path = self.select_path(source['switch'], target['switch'])
        elapsed = (time.perf_counter() - start) * 1000
        if not path:
            self.record('events', ['no_path', '%s -> %s' % (ip.src, ip.dst)])
            return
        match = dict(eth_type=0x0800, eth_src=eth.src, eth_dst=eth.dst,
                     ipv4_src=ip.src, ipv4_dst=ip.dst, ip_proto=ip.proto)
        segment = pkt.get_protocol(tcp.tcp) or pkt.get_protocol(udp.udp)
        sport, dport = '', ''
        if segment:
            prefix = 'tcp' if ip.proto == 6 else 'udp'
            sport, dport = segment.src_port, segment.dst_port
            match[prefix + '_src'], match[prefix + '_dst'] = sport, dport
        self.serial += 1
        serial = self.serial
        waiting = set()
        first_out = target['port'] if len(path) == 1 else output_port(self.cfg, path[0], path[1])
        self.route_installed(serial, path, source, target)
        # Install egress to ingress and wait for barriers on every switch before releasing first packet.
        for i in reversed(range(len(path))):
            node = path[i]
            node_dp = self.dps[node]
            p = node_dp.ofproto_parser
            out = target['port'] if i == len(path) - 1 else output_port(self.cfg, node, path[i + 1])
            incoming = source['port'] if i == 0 else output_port(self.cfg, node, path[i - 1])
            self.add_rule(node_dp, dict(match, in_port=incoming), [p.OFPActionOutput(out)], 10, COOKIE | serial, 30)
            barrier = p.OFPBarrierRequest(node_dp)
            node_dp.set_xid(barrier)
            waiting.add((node, barrier.xid))
            node_dp.send_msg(barrier)
        self.pending[serial] = dict(waiting=waiting, dp=dp, inp=inp, out=first_out,
                                    data=msg.data, deadline=time.monotonic() + 3)
        self.record('routes', [ip.src, ip.dst, ip.proto, sport, dport, '-'.join(map(str, path)), elapsed])

    @set_ev_cls(ofp_event.EventOFPBarrierReply, MAIN_DISPATCHER)
    def barrier(self, ev):
        key = (ev.msg.datapath.id, ev.msg.xid)
        for serial, item in list(self.pending.items()):
            item['waiting'].discard(key)
            if not item['waiting']:
                self.send_packet(item['dp'], item['inp'], item['out'], item['data'])
                self.pending.pop(serial, None)

    @set_ev_cls(ofp_event.EventOFPErrorMsg, [CONFIG_DISPATCHER, MAIN_DISPATCHER])
    def error(self, ev):
        self.logger.error('OpenFlow error: dp=%s type=%s code=%s', ev.msg.datapath.id, ev.msg.type, ev.msg.code)
        self.invalidate('OpenFlow error; pending first packets discarded')

    def monitor(self):
        prev_time = time.monotonic()
        usage = resource.getrusage(resource.RUSAGE_SELF)
        prev_cpu = usage.ru_utime + usage.ru_stime
        while True:
            now = time.monotonic()
            usage = resource.getrusage(resource.RUSAGE_SELF)
            cpu = usage.ru_utime + usage.ru_stime
            if now > prev_time:
                self.record('controller', [100 * (cpu - prev_cpu) / (now - prev_time),
                    usage.ru_maxrss, len(self.dps), len(self.pending)])
            prev_cpu, prev_time = cpu, now
            for dp in list(self.dps.values()):
                dp.send_msg(dp.ofproto_parser.OFPPortStatsRequest(dp, 0, dp.ofproto.OFPP_ANY))
            for serial, item in list(self.pending.items()):
                if time.monotonic() > item['deadline']:
                    self.pending.pop(serial, None)
                    self.record('events', ['barrier_timeout', serial])
            self.poll_extra()
            hub.sleep(self.cfg['poll_seconds'])

    @set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)
    def stats(self, ev):
        dp = ev.msg.datapath
        for s in ev.msg.body:
            if s.port_no >= dp.ofproto.OFPP_MAX:
                continue
            key = (dp.id, s.port_no)
            sample = (s.duration_sec + s.duration_nsec / 1e9, s.tx_bytes)
            rate = tx_rate(self.previous.get(key), sample)
            self.previous[key] = sample
            capacity = None
            for e in self.cfg['links']:
                if key in ((e['a'], e['a_port']), (e['b'], e['b_port'])):
                    capacity = e['capacity_mbps'] * 1e6
            for h in self.cfg['hosts']:
                if key == (h['switch'], h['port']):
                    capacity = h['capacity_mbps'] * 1e6
            self.record('ports', [dp.id, s.port_no, s.tx_bytes, s.rx_bytes, s.tx_packets, s.rx_packets,
                s.rx_dropped, s.tx_dropped, s.rx_errors, s.tx_errors,
                '' if rate is None else rate, '' if capacity is None else capacity,
                '' if rate is None or capacity is None else rate / capacity])
