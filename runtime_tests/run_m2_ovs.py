#!/usr/bin/env python3
"""Requires the external compiled OVS 3.3 / CPython3.8 test backend.
SDN_OVS_BACKEND=/path/to/sdn_lab_v03 python3 runtime_tests/run_m2_ovs.py ...
Dummy/TCP streams validate forwarding, not GNS3 QoS or physical energy.
"""
import argparse
import json
from pathlib import Path
import sys
import time
import traceback
from ovs_support import Lab, wait_for


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--scenario', choices=['basic', 'sleep_wake', 'congestion'], default='basic')
    a = p.parse_args()
    if a.output.exists():
        raise SystemExit('Output exists')
    lab = Lab(a.output, 'M2', a.scenario != 'basic', a.scenario == 'congestion', 'fast')
    checks = []
    def check(name, ok, detail=None):
        checks.append(dict(name=name, passed=bool(ok), detail=detail))
        print(name, 'PASS' if ok else 'FAIL', flush=True)
        if not ok:
            raise AssertionError(name)
    try:
        lab.start()
        check('five_real_openflow_connections', True)
        before = lab.received(1)
        lab.inject(arp=True)
        wait_for(lambda: lab.received(1) > before)
        check('proxy_arp_forwarding', True)
        before = lab.received(3)
        lab.inject()
        wait_for(lambda: lab.received(3) > before)
        rows = lab.read_csv('hybrid')
        check('first_flow_committed_dijkstra_seed', any(r['stage'] == 'COMMITTED_DIJKSTRA_SEED' and r['path'] == '1-2-4' for r in rows))
        if a.scenario == 'basic':
            for sport in range(10002, 10008):
                before = lab.received(3)
                lab.inject(sport=sport)
                wait_for(lambda: lab.received(3) > before)
            check('six_additional_flows_committed_by_aco', sum(r['stage'] == 'COMMITTED_ACO' for r in lab.read_csv('hybrid')) == 6)
            # Same established flow forwards in OVS without another route decision.
            count = len(lab.read_csv('routes'))
            before = lab.received(3)
            lab.inject()
            wait_for(lambda: lab.received(3) > before)
            check('existing_flow_forwarded_without_new_decision', len(lab.read_csv('routes')) == count)
            before = lab.received(1)
            lab.inject(3, 1, 5001, 10001)
            wait_for(lambda: lab.received(1) > before)
            check('reverse_direction_forwarding', True)
            check('pheromone_recorded', (lab.logs/'pheromone.jsonl').stat().st_size > 0)
            check('shadow_all_core_links_active', set(lab.states().values()) == {'ACTIVE'})
        else:
            last = [0.0]
            def backups_asleep():
                if time.monotonic() - last[0] > .75:
                    lab.inject()
                    last[0] = time.monotonic()
                return all(lab.states().get(k) == 'SLEEP' for k in ('L3', 'L4', 'L5', 'L6'))
            wait_for(backups_asleep, 25, .2)
            check('unused_backup_ports_sleep', True, lab.states())
            check('active_flow_path_protected', all(lab.states().get(k) == 'ACTIVE' for k in ('L1', 'L2')))
            if a.scenario == 'sleep_wake':
                lab.portmod(1, 3, False)
                time.sleep(.5)
                before = lab.received(3)
                def recovered():
                    lab.inject(sport=10100)
                    return lab.received(3) > before
                wait_for(recovered, 12, .25)
                check('wake_and_frame_delivery_after_external_failure', True, lab.states())
                check('failed_path_excluded', any(r['src_port'] == '10100' and r['path'] != '1-2-4' for r in lab.read_csv('routes')))
            else:
                started = time.monotonic()
                deadline = started + 5
                while time.monotonic() < deadline:
                    lab.inject()
                    time.sleep(.025)
                    if time.monotonic() - started > 2 and all(lab.states().get(k) == 'ACTIVE' for k in ('L3', 'L4')):
                        break
                wait_for(lambda: any('sustained utilization' in r['reason'] for r in lab.read_csv('decisions')), 6)
                check('counter_threshold_wakes_spare', True)
                wait_for(lambda: all(lab.states().get(k) == 'ACTIVE' for k in ('L3', 'L4')), 8)
                # Select while measured traffic is still high; after the load
                # stops, preferring the original path is valid behavior.
                rows = [r for r in lab.read_csv('ports') if r['dpid'] == '1' and r['port'] == '3' and r['tx_utilization']]
                check('seed_path_still_saturated_at_new_flow', bool(rows) and float(rows[-1]['tx_utilization']) >= .9)
                before = lab.received(4)
                lab.inject(2, 4, 10200, 5002)
                wait_for(lambda: lab.received(4) > before)
                check('new_flow_uses_awakened_spare', any(r['src_port'] == '10200' and r['path'] != '1-2-4' for r in lab.read_csv('routes')))
                check('spare_flow_selected_by_aco', any(r['stage'] == 'COMMITTED_ACO' and r['path'] != '1-2-4' for r in lab.read_csv('hybrid')))
        lab.snapshot('final')
        errors = [r for r in lab.read_csv('events') if r['event'] in ('barrier_timeout', 'energy_control_disabled')]
        check('no_barrier_timeout_or_energy_fault', not errors, errors)
    except Exception as exc:
        checks.append(dict(name='unhandled_failure', passed=False, detail=str(exc)))
        (lab.output/'failure_traceback.txt').write_text(traceback.format_exc())
        print(traceback.format_exc(), flush=True)
    finally:
        (lab.output/'checks.json').write_text(json.dumps(checks, indent=2))
        lab.close()
    return 0 if checks and all(r['passed'] for r in checks) else 1

if __name__ == '__main__':
    sys.exit(main())
