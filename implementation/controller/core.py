"""Pure functions shared by the M0 controller and offline validation."""
from collections import deque


def shortest_path(config, src, dst, connected, live):
    graph = {s: [] for s in connected}
    for edge in config['links']:
        a, ap, b, bp = edge['a'], edge['a_port'], edge['b'], edge['b_port']
        if a in connected and b in connected and live.get((a, ap), False) and live.get((b, bp), False):
            graph[a].append(b)
            graph[b].append(a)
    if src not in graph or dst not in graph:
        return None
    todo = deque([[src]])
    seen = {src}
    while todo:
        path = todo.popleft()
        if path[-1] == dst:
            return path
        for node in sorted(graph[path[-1]]):
            if node not in seen:
                seen.add(node)
                todo.append(path + [node])
    return None


def output_port(config, node, next_node):
    for edge in config['links']:
        if (edge['a'], edge['b']) == (node, next_node):
            return edge['a_port']
        if (edge['b'], edge['a']) == (node, next_node):
            return edge['b_port']
    raise ValueError('No such link')


def tx_rate(previous, current):
    """Samples are (switch port duration seconds, tx_bytes); None on reset."""
    if previous is None:
        return None
    dt, db = current[0] - previous[0], current[1] - previous[1]
    if dt <= 0 or db < 0:
        return None
    return 8.0 * db / dt


def validate(config):
    occupied = set()
    for edge in config['links']:
        assert edge['a'] != edge['b']
        assert edge['capacity_mbps'] > 0
        for end in ('a', 'b'):
            key = (edge[end], edge[end + '_port'])
            assert key not in occupied, 'Duplicate port: %s' % (key,)
            occupied.add(key)
    ips, macs = set(), set()
    for host in config['hosts']:
        key = (host['switch'], host['port'])
        assert key not in occupied
        assert host['ip'] not in ips and host['mac'] not in macs
        occupied.add(key)
        ips.add(host['ip'])
        macs.add(host['mac'])
    return True
