#!/usr/bin/env bash
set -euo pipefail
# Dedicated Linux lab host, data on eth1 and OOB management on eth0.
# Default is dry-run; positional second argument --apply performs changes.
case "${1:-}" in
  1|2|3|4) host_id="$1" ;;
  *) echo 'Usage: sudo bash scripts/configure_host.sh 1 [--apply]'; exit 2 ;;
esac
mode="${2:-}"
if [[ -n "$mode" && "$mode" != --apply ]]; then exit 2; fi
run() { printf '%q ' "$@"; printf '\n'; if [[ "$mode" == --apply ]]; then "$@"; fi; }
if [[ "$mode" == --apply ]]; then
  if [[ -n "$(ip -4 -o addr show dev eth1)" ]]; then
    echo 'REFUSED: eth1 already has IPv4. Inspect configuration before applying.'; exit 1
  fi
fi
printf -v mac '02:00:00:00:00:%02x' "$host_id"
run ip link set eth1 down
run ip link set eth1 address "$mac"
run ip addr add "10.0.0.$host_id/24" dev eth1
run ip link set eth1 up
run tc qdisc replace dev eth1 root tbf rate 1000mbit burst 1mb latency 50ms
