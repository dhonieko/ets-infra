import copy
import json
import math
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'controller'))
from aco_core import HybridACO


class ACOTests(unittest.TestCase):
    def setUp(self):
        self.cfg = json.loads((Path(__file__).resolve().parents[1] / 'config/topology.json').read_text())
        self.engine = HybridACO(self.cfg)
        self.states = {e['id']: 'ACTIVE' for e in self.cfg['links']}
        self.util = {key: 0.0 for key in self.states}

    def choose(self, **kwargs):
        return self.engine.choose(1, 4, set(range(1, 6)), self.states, self.util, **kwargs)

    def test_first_route_dijkstra_seed(self):
        out = self.choose()
        self.assertEqual(out['stage'], 'DIJKSTRA_SEED')
        self.assertEqual(out['path'], [1, 2, 4])
        tau = self.engine.tau[(1, 4)]
        self.assertEqual(tau['L1'], 5)
        self.assertEqual(tau['L3'], 1)

    def test_next_route_uses_ants(self):
        self.choose()
        out = self.choose()
        self.assertEqual(out['stage'], 'ACO')
        self.assertGreater(out['ants_success'], 0)

    def test_saturated_seed_path_is_excluded(self):
        self.choose()
        self.util.update(L1=.95, L2=.95)
        for _ in range(20):
            out = self.choose()
            self.assertNotIn(2, out['path'])
            self.assertEqual(out['stage'], 'ACO')

    def test_failed_link_never_used(self):
        self.states['L1'] = 'FAILED'
        for _ in range(20):
            self.assertNotIn(2, self.choose()['path'])

    def test_unknown_stats_excluded(self):
        self.util = {}
        self.assertIsNone(self.choose())

    def test_nan_util_excluded(self):
        self.util = {key: float('nan') for key in self.states}
        self.assertIsNone(self.choose())

    def test_sleep_requires_explicit_planning_flag(self):
        self.states = {key: 'SLEEP' for key in self.states}
        self.assertIsNone(self.choose())
        self.assertIsNotNone(self.choose(allow_sleep=True))

    def test_waking_not_usable_even_in_planning(self):
        self.states = {key: 'WAKING' for key in self.states}
        self.assertIsNone(self.choose(allow_sleep=True))

    def test_evaporation_floor_and_reward_ceiling(self):
        self.choose()
        for _ in range(1000):
            self.engine.evaporate()
        self.assertTrue(all(x >= .05 for x in self.engine.tau[(1, 4)].values()))
        self.engine.deposit((1, 4), [1, 2, 4], 1e9)
        self.assertEqual(self.engine.tau[(1, 4)]['L1'], 10)

    def test_reproducible_seed(self):
        other = HybridACO(copy.deepcopy(self.cfg))
        a = [self.choose() for _ in range(20)]
        b = [other.choose(1, 4, set(range(1, 6)), self.states, self.util) for _ in range(20)]
        self.assertEqual(a, b)

    def test_reverse_direction_seeds_separately(self):
        self.choose()
        out = self.engine.choose(4, 1, set(range(1, 6)), self.states, self.util)
        self.assertEqual(out['stage'], 'DIJKSTRA_SEED')

    def test_ants_simple_paths_on_cyclic_graph(self):
        self.cfg['links'].append(dict(id='L7', a=2, b=3, a_port=8, b_port=8,
            capacity_mbps=100, port_active_w=1, port_sleep_w=.1))
        engine = HybridACO(self.cfg)
        states = dict(self.states, L7='ACTIVE')
        util = dict(self.util, L7=0)
        for _ in range(50):
            path = engine.choose(1, 4, set(range(1, 6)), states, util)['path']
            self.assertEqual(len(path), len(set(path)))

    def test_pair_storage_bound(self):
        self.cfg['aco']['max_pairs'] = 2
        engine = HybridACO(self.cfg)
        for pair in [(1, 4), (4, 1), (2, 3)]:
            engine.trails(pair)
        self.assertEqual(len(engine.tau), 2)

    def test_invalid_configuration_rejected(self):
        for key, value in [('rho', 0), ('ants', 999999), ('tau_min', 100), ('energy_scale_w', 0)]:
            cfg = copy.deepcopy(self.cfg)
            cfg['aco'][key] = value
            with self.assertRaises(ValueError):
                HybridACO(cfg)

    def test_no_path_before_switch_connected(self):
        self.assertIsNone(self.engine.choose(1, 4, {1}, self.states, self.util))

    def test_dead_end_ants_have_explicit_fallback(self):
        self.choose()
        self.engine.ant = lambda *args: None
        self.assertEqual(self.choose()['stage'], 'DIJKSTRA_FALLBACK')

    def test_local_path_has_no_division_by_zero(self):
        self.assertEqual(self.engine.choose(1, 1, {1}, {}, {})['stage'], 'LOCAL')

    def test_pheromone_stays_finite_over_many_flows(self):
        for _ in range(200):
            self.choose()
        self.assertTrue(all(math.isfinite(v) and .05 <= v <= 10 for v in self.engine.tau[(1, 4)].values()))

if __name__ == '__main__':
    unittest.main()
