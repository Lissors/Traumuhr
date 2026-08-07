#!/bin/bash
# Traumuhr captive portal helpers (run as root via sudoers).
# 1) AP DNS sinkhole: all names -> 192.168.4.1 (NM dnsmasq-shared)
# 2) TCP :80 → backend :8080 via nftables — only if nginx is NOT on :80
#    (Gateway-Modus: nginx liefert Portal + /media/ selbst)

set -e
BACKEND_PORT="${1:-8080}"
AP_IP="${2:-192.168.4.1}"
NFT=/usr/sbin/nft

mkdir -p /etc/NetworkManager/dnsmasq-shared.d
cat > /etc/NetworkManager/dnsmasq-shared.d/traumuhr-captive.conf <<EOF
# Captive portal: resolve every hostname to Traumuhr AP
address=/#/${AP_IP}
EOF

# nginx owns public :80 → no NAT redirect (would steal the port)
if command -v nginx >/dev/null 2>&1 && systemctl is-active --quiet nginx 2>/dev/null; then
  if ss -lnt 2>/dev/null | grep -qE '[:.]80\s'; then
    $NFT delete table ip traumuhr 2>/dev/null || true
    exit 0
  fi
fi

# Fallback: redirect TCP :80 -> backend :8080
$NFT delete table ip traumuhr 2>/dev/null || true
$NFT add table ip traumuhr
$NFT add chain ip traumuhr prerouting \
  '{ type nat hook prerouting priority dstnat; policy accept; }'
$NFT add rule ip traumuhr prerouting tcp dport 80 redirect to :"$BACKEND_PORT"
$NFT add chain ip traumuhr output \
  '{ type nat hook output priority -100; policy accept; }'
$NFT add rule ip traumuhr output tcp dport 80 redirect to :"$BACKEND_PORT"
