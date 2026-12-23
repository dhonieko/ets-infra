"""Bounded stochastic Dijkstra-seeded ACO. No Ryu dependency.

Pheromone per ordered attachment-switch pair, undirected edge. Utilization is
the maximum endpoint TX fraction, a conservative full-duplex approximation.
This is telemetry-based best effort, not bandwidth reservation.
"""
import heapq
import math
import random
from energy_core import edge_ids_for_path, validate_energy


class HybridACO:
    def __init__(self, config):
        validate_energy(config)
        self.cfg, self.p = config, config['aco']
        p = self.p
        for key in ('alpha', 'beta', 'q', 'energy_scale_w'):
            if not math.isfinite(p[key]) or p[key] <= 0:
                raise ValueError('Invalid ACO parameter: ' + key)
        if not 0 < p['rho'] < 1 or not 0 < p['exploration'] < 1:
            raise ValueError('Invalid evaporation/exploration')
        if not 0 < p['tau_min'] <= p['tau_initial'] <= p['tau_seed'] <= p['tau_max']:
            raise ValueError('Invalid pheromone bounds')
        for key, limit in (('ants', 256), ('iterations', 32), ('max_pairs', 4096)):
            if type(p[key]) is not int or not 1 <= p[key] <= limit:
                raise ValueError('Invalid bounded parameter: ' + key)
        self.rng = random.Random(p['seed'])
        self.edges = {e['id']: e for e in config['links']}
        self.tau, self.seeded = {}, set()

    def trails(self, pair):
        if pair not in self.tau:
            if len(self.tau) >= self.p['max_pairs']:
                # Deterministic FIFO bound; evicted pair will be seeded anew.
                old = next(iter(self.tau))
                del self.tau[old]
                self.seeded.discard(old)
            self.tau[pair] = {key: self.p['tau_initial'] for key in self.edges}
        return self.tau[pair]

    def graph(self, connected, states, utilization, allow_sleep=False):
        graph = {n: [] for n in connected}
        for key, e in self.edges.items():
            state, util = states.get(key), utilization.get(key)
            if e['a'] not in graph or e['b'] not in graph:
                continue
            if state == 'SLEEP' and allow_sleep:
                util = 0.0
            elif state != 'ACTIVE' or util is None:
                continue  # Never infer spare capacity from missing/stale stats.
            if not math.isfinite(util) or util < 0 or util >= self.cfg['energy']['max_utilization']:
                continue
            cost = 1.0 + self.cfg['energy']['utilization_penalty_w'] * util * util / self.p['energy_scale_w']
            if state == 'SLEEP':
                wake_w = 2 * (e['port_active_w'] - e['port_sleep_w'])
                wake_w += self.cfg['energy']['transition_j_per_link'] / self.cfg['energy']['expected_idle_seconds']
                cost += wake_w / self.p['energy_scale_w']
            # Fraction of residual bandwidth; heterogeneous-capacity extension
            # would additionally need per-flow demand and admission control.
            eta = (1.0 - util) / cost
            graph[e['a']].append((e['b'], key, cost, eta))
            graph[e['b']].append((e['a'], key, cost, eta))
        for arcs in graph.values():
            arcs.sort()
        return graph

    @staticmethod
    def dijkstra(graph, src, dst):
        if src not in graph or dst not in graph:
            return None
        todo, seen = [(0.0, (src,))], set()
        while todo:
            cost, path = heapq.heappop(todo)
            node = path[-1]
            if node in seen:
                continue
            seen.add(node)
            if node == dst:
                return list(path)
            for other, _, weight, _ in graph[node]:
                if other not in seen:
                    heapq.heappush(todo, (cost + weight, path + (other,)))
        return None

    def weighted(self, values, weights):
        target = self.rng.random() * sum(weights)
        for value, weight in zip(values, weights):
            target -= weight
            if target <= 0:
                return value
        return values[-1]

    def ant(self, graph, src, dst, tau):
        if src not in graph or dst not in graph:
            return None
        path = [src]
        # Tabu list makes every ant loop-free; dead ends are discarded.
        while path[-1] != dst and len(path) < len(graph):
            arcs = [a for a in graph[path[-1]] if a[0] not in path]
            if not arcs:
                return None
            if self.rng.random() < self.p['exploration']:
                arc = self.rng.choice(arcs)
            else:
                arc = self.weighted(arcs, [tau[a[1]] ** self.p['alpha'] * a[3] ** self.p['beta'] for a in arcs])
            path.append(arc[0])
        return path if path[-1] == dst else None

    def score(self, graph, path):
        # Sum cost/residual fraction: penalizes congestion and activation.
        return sum(1.0 / next(a[3] for a in graph[u] if a[0] == v) for u, v in zip(path, path[1:]))

    def evaporate(self, pair=None):
        for key in ([pair] if pair is not None else list(self.tau)):
            for edge, value in self.tau[key].items():
                self.tau[key][edge] = max(self.p['tau_min'], (1 - self.p['rho']) * value)

    def deposit(self, pair, path, amount):
        if not math.isfinite(amount) or amount < 0:
            raise ValueError('Invalid pheromone deposit')
        tau = self.trails(pair)
        for key in edge_ids_for_path(self.cfg, path):
            tau[key] = min(self.p['tau_max'], tau[key] + amount)

    def choose(self, src, dst, connected, states, utilization, allow_sleep=False):
        pair = (src, dst)
        graph = self.graph(connected, states, utilization, allow_sleep)
        if src == dst and src in graph:
            return {'path': [src], 'stage': 'LOCAL', 'score': 0.0, 'ants_success': 0}
        tau = self.trails(pair)
        if pair not in self.seeded:
            path = self.dijkstra(graph, src, dst)
            if path is None:
                return None
            for key in edge_ids_for_path(self.cfg, path):
                tau[key] = self.p['tau_seed']
            self.seeded.add(pair)
            return {'path': path, 'stage': 'DIJKSTRA_SEED', 'score': self.score(graph, path), 'ants_success': 0}
        candidates, successes = {}, 0
        for _ in range(self.p['iterations']):
            paths = []
            for _ in range(self.p['ants']):
                path = self.ant(graph, src, dst, tau)
                if path is not None:
                    paths.append(path)
                    candidates[tuple(path)] = self.score(graph, path)
                    successes += 1
            self.evaporate(pair)
            for path in paths:
                self.deposit(pair, path, self.p['q'] / (max(self.score(graph, path), 1e-9) * self.p['ants']))
        if not candidates:
            # Explicit, logged recovery if finite ant budget misses a valid path.
            path = self.dijkstra(graph, src, dst)
            if path is None:
                return None
            return {'path': path, 'stage': 'DIJKSTRA_FALLBACK', 'score': self.score(graph, path), 'ants_success': 0}
        paths = sorted(candidates)
        weights = []
        for path in paths:
            ids = edge_ids_for_path(self.cfg, path)
            trail = math.exp(sum(math.log(tau[k]) for k in ids) / len(ids))
            weights.append(trail ** self.p['alpha'] / max(candidates[path], 1e-9) ** self.p['beta'])
        path = self.weighted(paths, weights)
        return {'path': list(path), 'stage': 'ACO', 'score': candidates[path], 'ants_success': successes}
