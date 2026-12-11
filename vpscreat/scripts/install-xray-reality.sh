#!/usr/bin/env bash
set -euo pipefail

connection="${SSH_CONNECTION:-}"
SSH_PORT="${1:-${connection##* }}"
REALITY_PORT="${REALITY_PORT:-443}"
SERVER_NAME="${SERVER_NAME:-www.lovelive-anime.jp}"
DEST="${DEST:-www.lovelive-anime.jp:443}"
fail() { echo "VPSCREAT_ERROR $1"; exit 1; }
stage() { echo "VPSCREAT_STAGE $1"; }
stage preflight
[[ $EUID == 0 ]] || fail privilege
[[ "$SSH_PORT" =~ ^[1-9][0-9]{0,4}$ ]] && (( SSH_PORT <= 65535 )) || fail ssh_port
. /etc/os-release
case "${ID}:${VERSION_ID}" in ubuntu:22.04|ubuntu:24.04|debian:11|debian:12) ;; *) fail os;; esac
[[ -d /run/systemd/system ]] && command -v ss >/dev/null || fail os
exec 9>/run/lock/vpscreat.lock
flock -n 9 || fail busy
envfile=/root/xray-reality-client.env
config=/usr/local/etc/xray/config.json
marker=/root/.vpscreat-checksums
listening() { ss -H -ltnp "sport = :${REALITY_PORT}" | grep -q '"xray"'; }
work=$(mktemp -d)
probe_pid=
cleanup() {
  if [[ -n "$probe_pid" ]]; then kill "$probe_pid" 2>/dev/null || true; fi
  rm -rf -- "$work"
}
trap cleanup EXIT
verify_proxy() {
  stage verify
  local local_port
  local_port=$(shuf -i 30000-60000 -n 1)
  cat > "$work/probe.json" <<EOF
{
  "inbounds":[{"listen":"127.0.0.1","port":$local_port,"protocol":"socks","settings":{"udp":false}}],
  "outbounds":[{"protocol":"vless","settings":{"vnext":[{"address":"127.0.0.1","port":$PORT,"users":[{"id":"$UUID","encryption":"none","flow":"xtls-rprx-vision"}]}]},
    "streamSettings":{"network":"tcp","security":"reality","realitySettings":{"serverName":"$SERVER_NAME","fingerprint":"chrome","password":"$PUBLIC_KEY","shortId":"$SHORT_ID"}}}]
}
EOF
  /usr/local/bin/xray run -config "$work/probe.json" > "$work/probe.log" 2>&1 &
  probe_pid=$!
  for attempt in {1..10}; do
    kill -0 "$probe_pid" 2>/dev/null || fail handshake
    [[ -n "$(ss -H -ltnp "sport = :$local_port" | grep "pid=$probe_pid,")" ]] && break
    sleep 1
  done
  kill -0 "$probe_pid" 2>/dev/null || fail handshake
  curl --fail --silent --show-error --max-time 20 --noproxy '' \
    --proxy "socks5h://127.0.0.1:$local_port" https://api.ipify.org | grep -Eq '^[0-9.]+$' || fail handshake
}
if [[ -f $marker ]]; then
  sha256sum --status -c "$marker" && systemctl is-active --quiet xray && listening || fail changed
  . "$envfile"
  verify_proxy
  stage ready
  exit 0
fi
if [[ -e "$config" || -e "$envfile" || -d /etc/x-ui || -d /usr/local/x-ui ]] ||
   command -v xray >/dev/null || systemctl cat xray.service >/dev/null 2>&1; then
  fail existing
fi
[[ -z "$(ss -H -ltn "sport = :${REALITY_PORT}")" ]] || fail occupied
stage install
export DEBIAN_FRONTEND=noninteractive
apt-get -qq update
apt-get -qq install -y curl openssl ca-certificates unzip
curl -fsSL --retry 2 https://raw.githubusercontent.com/XTLS/Xray-install/9d3ad49a3294d4c1d042f1fb6a16360b4d1befd1/install-release.sh -o "$work/install.sh"
bash "$work/install.sh" install --version 26.11.9 </dev/null
stage configure

UUID_VAL="$(cat /proc/sys/kernel/random/uuid)"
KEYS="$(/usr/local/bin/xray x25519)"
PRIVATE_KEY="$(echo "${KEYS}" | awk '/PrivateKey:/ {print $2}')"
PUBLIC_KEY="$(echo "${KEYS}" | awk -F': ' '/PublicKey/ {print $2}')"
SHORT_ID="$(openssl rand -hex 8)"

if [[ -z "${PRIVATE_KEY}" || -z "${PUBLIC_KEY}" ]]; then
  fail keys
fi

cat > "$work/config.json" <<EOF
{
  "log": {"loglevel": "warning"},
  "inbounds": [{
    "tag": "vless-reality",
    "listen": "${LISTEN_IP:-0.0.0.0}",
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
          "target": "${DEST}",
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

/usr/local/bin/xray run -test -config "$work/config.json"
install -m 640 -o root -g xray "$work/config.json" "$config"
if command -v ufw >/dev/null && LC_ALL=C ufw status | grep -q '^Status: active'; then
  ufw allow "${SSH_PORT}/tcp" >/dev/null
  ufw allow "${REALITY_PORT}/tcp" >/dev/null
fi
systemctl enable xray >/dev/null
systemctl restart xray
for attempt in {1..15}; do listening && break; sleep 1; done
systemctl is-active --quiet xray && listening || fail service
umask 077
PUBLIC_IP="$(curl -4 -fsS --max-time 5 https://api.ipify.org || true)"
[[ "$PUBLIC_IP" =~ ^[0-9]+(\.[0-9]+){3}$ ]] || PUBLIC_IP=""
cat > "$envfile" <<EOF
VPS_IP=${PUBLIC_IP}
PORT=${REALITY_PORT}
UUID=${UUID_VAL}
PUBLIC_KEY=${PUBLIC_KEY}
SHORT_ID=${SHORT_ID}
SERVER_NAME=${SERVER_NAME}
DEST=${DEST}
FLOW=xtls-rprx-vision
EOF
sha256sum "$config" "$envfile" > "$marker"
. "$envfile"
verify_proxy
stage ready
