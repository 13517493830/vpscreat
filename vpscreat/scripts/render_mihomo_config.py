import pathlib
import re
from ipaddress import ip_address
from uuid import UUID


ROOT = pathlib.Path.cwd()
ENV_FILE = ROOT / ".secrets" / "xray-reality-client.env"


def parse_env(path):
    values = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    return values


def main():
    data = parse_env(ENV_FILE)
    output_dir = ROOT / "outputs"
    output_dir.mkdir(exist_ok=True)
    content = render(data)
    output = output_dir / f"mihomo-client-{data['VPS_IP'].replace(':', '-')}.yaml"
    output.write_text(content, encoding="utf-8")
    print(output)


def render(data):
    ip_address(data["VPS_IP"])
    UUID(data["UUID"])
    if not (1 <= int(data["PORT"]) <= 65535
            and re.fullmatch(r"[A-Za-z0-9_-]{43}", data["PUBLIC_KEY"])
            and re.fullmatch(r"(?:[a-fA-F0-9]{2}){1,8}", data["SHORT_ID"])
            and re.fullmatch(r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", data["SERVER_NAME"])):
        raise ValueError("服务器返回的节点参数无效。")
    return f"""mixed-port: 7890
allow-lan: false
mode: rule
log-level: info
ipv6: false
geodata-mode: true
tcp-concurrent: true
unified-delay: true

sniffer:
  enable: true
  sniff:
    TLS:
      ports: [443, 8443]
    HTTP:
      ports: [80, 8080-8880]
      override-destination: true

dns:
  enable: true
  ipv6: false
  enhanced-mode: fake-ip
  fake-ip-range: 198.18.0.1/16
  fake-ip-filter:
    - "+.lan"
    - "+.local"
    - "*.arpa"
    - "time.*.com"
    - "ntp.*.com"
    - "+.msftconnecttest.com"
    - "+.msftncsi.com"
    - "captive.apple.com"
  default-nameserver:
    - 223.5.5.5
    - 119.29.29.29
  nameserver:
    - https://dns.alidns.com/dns-query
    - https://doh.pub/dns-query
  nameserver-policy:
    "geosite:cn,private":
      - https://dns.alidns.com/dns-query
      - https://doh.pub/dns-query
  fallback:
    - https://1.1.1.1/dns-query
    - https://8.8.8.8/dns-query
  fallback-filter:
    geoip: true
    geoip-code: CN

proxies:
  - name: us-vps
    type: vless
    server: {data['VPS_IP']}
    port: {data['PORT']}
    uuid: {data['UUID']}
    network: tcp
    udp: false
    tls: true
    flow: xtls-rprx-vision
    servername: {data['SERVER_NAME']}
    client-fingerprint: chrome
    reality-opts:
      public-key: {data['PUBLIC_KEY']}
      short-id: "{data['SHORT_ID']}"

proxy-groups:
  - name: PROXY
    type: select
    proxies:
      - us-vps
      - DIRECT

rules:
  - GEOSITE,category-ads-all,REJECT
  - AND,((NETWORK,udp),(GEOSITE,cn)),DIRECT
  - AND,((NETWORK,udp),(GEOSITE,private)),DIRECT
  - AND,((NETWORK,udp),(GEOIP,CN)),DIRECT
  - NETWORK,udp,REJECT
  - IP-CIDR6,fe80::/10,DIRECT,no-resolve
  - IP-CIDR6,fc00::/7,DIRECT,no-resolve
  - IP-CIDR6,::/0,REJECT,no-resolve
  - DOMAIN-SUFFIX,push.apple.com,DIRECT
  - DOMAIN-SUFFIX,cn,DIRECT
  - GEOSITE,private,DIRECT
  - GEOSITE,cn,DIRECT
  - GEOSITE,apple-cn,DIRECT
  - GEOSITE,category-games@cn,DIRECT
  - GEOSITE,geolocation-!cn,PROXY
  - IP-CIDR,127.0.0.0/8,DIRECT,no-resolve
  - IP-CIDR,10.0.0.0/8,DIRECT,no-resolve
  - IP-CIDR,172.16.0.0/12,DIRECT,no-resolve
  - IP-CIDR,192.168.0.0/16,DIRECT,no-resolve
  - IP-CIDR,169.254.0.0/16,DIRECT,no-resolve
  - IP-CIDR,224.0.0.0/4,DIRECT,no-resolve
  - GEOIP,CN,DIRECT,no-resolve
  - MATCH,PROXY
"""


if __name__ == "__main__":
    main()
