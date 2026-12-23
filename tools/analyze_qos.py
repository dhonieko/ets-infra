#!/usr/bin/env python3
"""Parse actual receiver iperf3 JSON and ping output. Does not invent measurements."""
import argparse
import json
from pathlib import Path
import re
import statistics


def analyze(iperf_text,ping_text):
    source=json.loads(iperf_text)
    if 'error' in source:raise ValueError('iperf3 error: '+source['error'])
    protocol=source.get('start',{}).get('test_start',{}).get('protocol')
    end=source.get('end',{})
    if protocol=='TCP':
        summary=end.get('sum_received')
    elif protocol=='UDP':
        summary=end.get('sum_received') or end.get('sum')
        # This tool expects the server (-s -1 -J) JSON, not sender-only counters.
        if summary and summary.get('sender') is True:raise ValueError('Supply receiver/server JSON')
    else:raise ValueError('Unknown iperf protocol')
    if not summary or 'bytes' not in summary:raise ValueError('Receiver summary missing')
    samples=[float(s) for s in re.findall(r'time=([0-9.]+)\s*ms',ping_text)]
    match=re.search(r'(\d+) packets transmitted,\s*(\d+) (?:packets )?received.*?([0-9.]+)% packet loss',ping_text)
    return {'protocol':protocol,'receiver_bytes':summary['bytes'],
        'receiver_throughput_mbps':summary['bits_per_second']/1e6,
        'receiver_udp_loss_percent':summary.get('lost_percent') if protocol=='UDP' else None,
        'receiver_udp_jitter_ms':summary.get('jitter_ms') if protocol=='UDP' else None,
        'ping_transmitted':int(match.group(1)) if match else None,
        'ping_received':int(match.group(2)) if match else None,
        'icmp_loss_percent':float(match.group(3)) if match else None,
        'rtt_mean_ms':statistics.mean(samples) if samples else None,
        'rtt_p95_ms':sorted(samples)[max(0,__import__('math').ceil(.95*len(samples))-1)] if samples else None,
        'mean_abs_successive_rtt_diff_ms':statistics.mean(abs(b-a) for a,b in zip(samples,samples[1:])) if len(samples)>1 else None,
        'rtt_samples':len(samples),'note':'RTT is round-trip; ICMP loss and UDP application loss are separate metrics.'}


def main():
    p=argparse.ArgumentParser();p.add_argument('--iperf',type=Path,required=True)
    p.add_argument('--ping',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.exists():raise SystemExit('Output already exists')
    result=analyze(a.iperf.read_text(),a.ping.read_text());a.output.write_text(json.dumps(result,indent=2)+'\n');print(a.output)
if __name__=='__main__':main()
