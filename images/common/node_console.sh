#!/bin/bash
set -uo pipefail
mkdir -p /var/log/sdn
if ! python3 /opt/sdn/bin/node_init.py > /var/log/sdn/startup.log 2>&1; then
  echo 'Node initialization failed; inspect /var/log/sdn/startup.log'
  tail -20 /var/log/sdn/startup.log
else
  echo 'SDN node initialized. Logs: /var/log/sdn'
fi
exec /bin/bash -l
