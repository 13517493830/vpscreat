#!/usr/bin/env bash
set -euo pipefail

SSH_PORT="${SSH_PORT:-7798}"
REALITY_PORT="${REALITY_PORT:-443}"
SERVER_NAME="${SERVER_NAME:-www.lovelive-anime.jp}"
DEST="${DEST:-www.lovelive-anime.jp:443}"
TIMEZONE="${TIMEZONE:-America/Los_Angeles}"

if [[ "${EUID}" -ne 0 ]]; then
  echo "Please run as root." >&2
  exit 1
fi

apt-get update -y
apt-get install -y curl wget sudo vim socat ufw openssl ca-certificates fail2ban unzip lsof

timedatectl set-timezone "${TIMEZONE}"

grep -q "net.core.default_qdisc=fq" /etc/sysctl.conf || echo "net.core.default_qdisc=fq" >> /etc/sysctl.conf
grep -q "net.ipv4.tcp_congestion_control=bbr" /etc/sysctl.conf || echo "net.ipv4.tcp_congestion_control=bbr" >> /etc/sysctl.conf
sysctl -p >/dev/null || true

bash -c "$(curl -L https://github.com/XTLS/Xray-install/raw/main/install-release.sh)" @ install

UUID_VAL="$(cat /proc/sys/kernel/random/uuid)"
KEYS="$(/usr/local/bin/xray x25519)"
PRIVATE_KEY="$(echo "${KEYS}" | awk '/PrivateKey:/ {print $2}')"
PUBLIC_KEY="$(echo "${KEYS}" | awk -F': ' '/PublicKey/ {print $2}')"
SHORT_ID="$(openssl rand -hex 8)"

if [[ -z "${PRIVATE_KEY}" || -z "${PUBLIC_KEY}" ]]; then
  echo "Failed to generate Reality keys." >&2
  echo "${KEYS}" >&2
  exit 1
fi

install -d -m 755 /usr/local/etc/xray
cat > /usr/local/etc/xray/config.json <<EOF
{
  "log": {"loglevel": "warning"},
  "inbounds": [{
    "tag": "vless-reality",
    "listen": "0.0.0.0",
    "port": ${REALITY_PORT},
    "protocol": "vless",
    "settings": {
      "clients": [{"id": "${UUID_VAL}", "flow": "xtls-rprx-vision"}],
      "decryption": "none"
    },
    "streamSettings": {
      "network": "tcp",
      "security": "reality",
      "realitySettings": {
        "show": false,
        "dest": "${DEST}",
        "xver": 0,
        "serverNames": ["${SERVER_NAME}"],
        "privateKey": "${PRIVATE_KEY}",
        "shortIds": ["${SHORT_ID}"]
      }
    },
    "sniffing": {"enabled": true, "destOverride": ["http", "tls", "quic"]}
  }],
  "outbounds": [
    {"protocol": "freedom", "tag": "direct"},
    {"protocol": "blackhole", "tag": "block"}
  ]
}
EOF

ufw allow "${SSH_PORT}/tcp" >/dev/null
ufw allow "${REALITY_PORT}/tcp" >/dev/null
yes | ufw enable >/dev/null 2>&1 || true
systemctl enable --now fail2ban >/dev/null 2>&1 || true

/usr/local/bin/xray run -test -config /usr/local/etc/xray/config.json
systemctl enable xray >/dev/null
systemctl restart xray

PUBLIC_IP="$(curl -4 -s --max-time 5 https://api.ipify.org || true)"
cat > /root/xray-reality-client.env <<EOF
VPS_IP=${PUBLIC_IP}
PORT=${REALITY_PORT}
UUID=${UUID_VAL}
PUBLIC_KEY=${PUBLIC_KEY}
SHORT_ID=${SHORT_ID}
SERVER_NAME=${SERVER_NAME}
DEST=${DEST}
FLOW=xtls-rprx-vision
EOF
chmod 600 /root/xray-reality-client.env

echo "Xray VLESS Reality is ready: ${PUBLIC_IP}:${REALITY_PORT}"
