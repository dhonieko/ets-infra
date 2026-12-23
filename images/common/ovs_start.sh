#!/bin/bash
set -euo pipefail
mkdir -p /var/run/openvswitch /etc/openvswitch /var/log/openvswitch
if [[ ! -f /etc/openvswitch/conf.db ]]; then
  ovsdb-tool create /etc/openvswitch/conf.db /usr/share/openvswitch/vswitch.ovsschema
fi
if ! ovs-appctl -t ovsdb-server version >/dev/null 2>&1; then
  ovsdb-server /etc/openvswitch/conf.db --remote=punix:/var/run/openvswitch/db.sock --pidfile --detach --log-file
fi
if ! ovs-appctl -t ovs-vswitchd version >/dev/null 2>&1; then
  ovs-vswitchd unix:/var/run/openvswitch/db.sock --pidfile --detach --log-file
fi
