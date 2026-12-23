import json
import sys
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'controller'))
from core import shortest_path, output_port, tx_rate, validate

class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.c=json.loads((ROOT/'config/topology.json').read_text())
        self.live={(e[end],e[end+'_port']):True for e in self.c['links'] for end in ('a','b')}
        self.connected={1,2,3,4,5}
    def path(self):
        return shortest_path(self.c,1,4,self.connected,self.live)
    def test_valid_configuration(self):
        self.assertTrue(validate(self.c))
    def test_baseline_tie_is_deterministic(self):
        self.assertEqual(self.path(),[1,2,4])
    def test_one_direction_down_excludes_whole_link(self):
        self.live[(2,1)]=False
        self.assertEqual(self.path(),[1,3,4])
    def test_failure_reroutes_to_third_path(self):
        self.live[(2,1)]=False
        self.live[(3,2)]=False
        self.assertEqual(self.path(),[1,5,4])
    def test_disconnected_destination(self):
        self.connected.remove(4)
        self.assertIsNone(self.path())
    def test_no_connected_path(self):
        for n in (3,4,5): self.live[(1,n)]=False
        self.assertIsNone(self.path())
    def test_unknown_port_is_not_assumed_live(self):
        self.live={}
        self.assertIsNone(self.path())
    def test_same_switch(self):
        self.assertEqual(shortest_path(self.c,1,1,{1},{}),[1])
    def test_output_ports_both_directions(self):
        self.assertEqual(output_port(self.c,1,2),3)
        self.assertEqual(output_port(self.c,2,1),1)
    def test_duplicate_port_rejected(self):
        self.c['hosts'][0]['port']=3
        with self.assertRaises(AssertionError):validate(self.c)
    def test_rate_from_duration(self):
        self.assertEqual(tx_rate((10,0),(12,25000000)),100000000)
    def test_reset_and_first_sample(self):
        for before,after in [(None,(1,2)),((5,10),(4,20)),((5,10),(6,2)),((5,10),(5,20))]:
            self.assertIsNone(tx_rate(before,after))

if __name__=='__main__':unittest.main()
