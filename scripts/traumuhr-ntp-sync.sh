#!/bin/sh
# Nach WLAN: timesyncd sofort neu anbinden (sonst ConnectionRetrySec ~30s Backoff).
set -eu
timedatectl set-ntp true 2>/dev/null || true
systemctl restart systemd-timesyncd.service
# kurz auf ersten Kontakt warten (Caller pollt NTPSynchronized weiter)
i=0
while [ "$i" -lt 40 ]; do
  synced=$(timedatectl show -p NTPSynchronized --value 2>/dev/null || echo no)
  if [ "$synced" = "yes" ]; then
    exit 0
  fi
  i=$((i + 1))
  sleep 0.25
done
exit 1
