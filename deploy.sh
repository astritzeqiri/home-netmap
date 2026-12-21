#!/bin/bash
# Deploy the Netmap UI into a Proxmox LXC (the one running NetAlertX) and restart it.
#   usage: ./deploy.sh <ctid>        (or NETMAP_CT=<ctid> ./deploy.sh)
# Run on the Proxmox host. Config (/etc/netmap/config.json in the container) is never overwritten.
set -e
CT=${1:-$NETMAP_CT}
[ -n "$CT" ] || { echo "usage: $0 <ctid>"; exit 1; }
SRC=$(cd "$(dirname "$0")/ui" && pwd)
pct exec "$CT" -- mkdir -p /opt/netmap/static/vendor
pct exec "$CT" -- bash -c 'install -d -m 700 /etc/netmap /var/lib/netmap-ui'
for f in "$SRC"/*.py; do pct push "$CT" "$f" "/opt/netmap/$(basename "$f")"; done
for f in $(cd "$SRC/static" && find . -type f); do pct push "$CT" "$SRC/static/$f" "/opt/netmap/static/$f"; done
pct push "$CT" "$SRC/netmap.service" /etc/systemd/system/netmap.service
pct exec "$CT" -- bash -c 'systemctl daemon-reload && systemctl enable -q netmap && systemctl restart netmap'
echo "deployed to CT $CT"
