"""Deterministic energy routing and conservative idle-link policy, no Ryu imports."""
import heapq
import math


def ends(edge):
    return ((edge['a'], edge['a_port']), (edge['b'], edge['b_port']))


def edge_ids_for_path(config, path):
    ids = []
    for a, b in zip(path, path[1:]):
        ids.append(next(e['id'] for e in config['links'] if {e['a'], e['b']} == {a, b}))
    return ids


def connected_hosts(config, active):
    hosts = {h['switch'] for h in config['hosts']}
    if not hosts:
        return True
    graph = {}
    for e in config['links']:
        if e['id'] in active:
            graph.setdefault(e['a'], set()).add(e['b'])
            graph.setdefault(e['b'], set()).add(e['a'])
    todo = [min(hosts)]
    seen = set(todo)
    while todo:
        for n in graph.get(todo.pop(), set()):
            if n not in seen:
                seen.add(n)
                todo.append(n)
    return hosts <= seen


def energy_path(config, src, dst, connected, states, utilization, allow_sleep=False, for_arp=False):
    """Dijkstra with nonnegative additive link costs. Stats-based, no admission guarantee.
    Sleep activation cost = additional modeled W + amortized transition J/seconds.
    All switches remain powered: no chassis activation costs.
    """
    if src not in connected or dst not in connected:
        return None
    energy = config['energy']
    graph = {}
    for e in config['links']:
        state = states.get(e['id'], 'UNKNOWN')
        if e['a'] not in connected or e['b'] not in connected:
            continue
        if state != 'ACTIVE' and not (allow_sleep and state == 'SLEEP'):
            continue
        util = utilization.get(e['id'], 0.0)
        if not for_arp and state == 'ACTIVE' and util >= energy['max_utilization']:
            continue
        cost = 0.001 + energy['utilization_penalty_w'] * util * util
        if state == 'SLEEP':
            cost += 2 * (e['port_active_w'] - e['port_sleep_w'])
            cost += energy['transition_j_per_link'] / energy['expected_idle_seconds']
        graph.setdefault(e['a'], []).append((e['b'], cost))
        graph.setdefault(e['b'], []).append((e['a'], cost))
    todo = [(0.0, 0, (src,))]
    best = {}
    while todo:
        cost, hops, path = heapq.heappop(todo)
        node = path[-1]
        if node in best:
            continue
        best[node] = cost
        if node == dst:
            return list(path)
        for other, weight in sorted(graph.get(node, [])):
            if other not in best:
                heapq.heappush(todo, (cost + weight, hops + 1, path + (other,)))
    return None


def modeled_power(config, admin_down):
    """All configured chassis and access ports stay on, even if OOB disconnects.
    Only explicitly reported admin-down core endpoints get assumed sleep power.
    """
    nodes = {e[x] for e in config['links'] for x in ('a', 'b')} | {h['switch'] for h in config['hosts']}
    core = sum(e['port_sleep_w'] if key in admin_down else e['port_active_w']
               for e in config['links'] for key in ends(e))
    access = sum(h.get('port_active_w', 1.0) for h in config['hosts'])
    return len(nodes) * config['energy']['switch_base_w'] + core + access


def validate_energy(config):
    ids = [e['id'] for e in config['links']]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate link id')
    pairs = [frozenset((e['a'], e['b'])) for e in config['links']]
    if len(pairs) != len(set(pairs)):
        raise ValueError('Parallel edges require a multigraph implementation; unsupported here')
    for e in config['links']:
        if not (math.isfinite(e['port_sleep_w']) and math.isfinite(e['port_active_w']) and
                0 <= e['port_sleep_w'] <= e['port_active_w']):
            raise ValueError('Invalid port power')
    p = config['energy']
    if not 0 < p['wake_threshold'] < p['max_utilization'] <= 1:
        raise ValueError('Invalid utilization thresholds')
    for key in ('expected_idle_seconds', 'idle_hold_seconds', 'minimum_dwell_seconds',
                'transition_timeout_seconds', 'stats_max_age_seconds', 'flow_max_age_seconds',
                'startup_grace_seconds', 'wake_consecutive_samples'):
        if not math.isfinite(p[key]) or p[key] <= 0:
            raise ValueError('Invalid parameter: ' + key)
    for key in ('transition_j_per_link', 'switch_base_w', 'utilization_penalty_w'):
        if not math.isfinite(p[key]) or p[key] < 0:
            raise ValueError('Invalid parameter: ' + key)
    return True


class IdlePolicy:
    def __init__(self, config, now=0):
        validate_energy(config)
        self.cfg, self.created = config, now
        self.links = {e['id']: dict(state='UNKNOWN', changed=now, idle_since=None,
                                   owned=False, high=0, high_sample=None) for e in config['links']}
        self.disabled = False

    def states(self):
        return {key: item['state'] for key, item in self.links.items()}

    def observe(self, key, both_up, both_down, known, now):
        item = self.links[key]
        old = item['state']
        if not known:
            state = old if old in ('SLEEPING', 'WAKING') else 'UNKNOWN'
        elif old == 'SLEEPING':
            state = 'SLEEP' if both_down else old
        elif old == 'WAKING':
            state = 'ACTIVE' if both_up else old
        elif item['owned'] and both_down:
            state = 'SLEEP'
        else:
            state = 'ACTIVE' if both_up else 'FAILED'
        if state != old:
            item.update(state=state, changed=now, idle_since=None)
            if state == 'ACTIVE':
                item['owned'] = False
        return state != old

    def request(self, key, wake, now):
        item = self.links[key]
        if wake:
            if item['state'] not in ('SLEEP', 'SLEEPING', 'FAILED', 'UNKNOWN') or not item['owned']:
                return False
            state = 'WAKING'
        else:
            if self.disabled or item['state'] != 'ACTIVE':
                return False
            state = 'SLEEPING'
        item.update(state=state, changed=now, idle_since=None, owned=True)
        return True

    def timed_out(self, now):
        timeout = self.cfg['energy']['transition_timeout_seconds']
        return [key for key, item in self.links.items()
                if item['state'] in ('SLEEPING', 'WAKING') and now - item['changed'] > timeout]

    def choose_sleep(self, telemetry, protected, snapshots_fresh, pending, now):
        p = self.cfg['energy']
        if (self.disabled or pending or not snapshots_fresh or
                now - self.created < p['startup_grace_seconds'] or
                any(x['state'] in ('SLEEPING', 'WAKING') for x in self.links.values())):
            for item in self.links.values():
                item['idle_since'] = None
            return None
        active = {key for key, item in self.links.items() if item['state'] == 'ACTIVE'}
        for e in self.cfg['links']:
            key, item = e['id'], self.links[e['id']]
            t = telemetry.get(key)
            safe = (key in active and key not in protected and t is not None and
                    now - t['time'] <= p['stats_max_age_seconds'] and t['idle'] and
                    now - item['changed'] >= p['minimum_dwell_seconds'])
            if not safe:
                item['idle_since'] = None
                continue
            if item['idle_since'] is None:
                item['idle_since'] = now
            saving_w = 2 * (e['port_active_w'] - e['port_sleep_w'])
            profitable = saving_w * p['expected_idle_seconds'] > 2 * p['transition_j_per_link']
            if (now - item['idle_since'] >= p['idle_hold_seconds'] and profitable and
                    connected_hosts(self.cfg, active - {key})):
                return key
        return None

    def congested(self, telemetry, now):
        p = self.cfg['energy']
        trigger = False
        for key, item in self.links.items():
            t = telemetry.get(key)
            if not t or now - t['time'] > p['stats_max_age_seconds'] or item['state'] != 'ACTIVE':
                item['high'] = 0
                continue
            # Count actual new telemetry samples, not repeated reads of one sample.
            if item['high_sample'] != t['time']:
                item['high_sample'] = t['time']
                item['high'] = item['high'] + 1 if t['util'] > p['wake_threshold'] else 0
            trigger = trigger or item['high'] >= p['wake_consecutive_samples']
        return trigger
