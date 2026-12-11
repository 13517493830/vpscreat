---
name: vpscreat
description: Build a usable VPS proxy from SSH connection details stored in a local config file. Use when the user provides a VPS IP, SSH port, username, and password and wants Codex to start directly from server setup: install Xray VLESS Reality, verify the service, generate a Clash Verge/Mihomo YAML profile, provide the Clash Verge download URL, and explain how to use rule-based split routing where China routes direct and foreign traffic routes through the VPS.
---

# VPS Reality Proxy

Use this skill to turn a fresh Ubuntu/Debian VPS into a self-use Xray VLESS Reality proxy and generate a Clash Verge / Mihomo client profile. Start from the provided VPS login config; do not include any document extraction or source-document review step.

## Assumptions

- Target OS: Ubuntu 22.04/24.04 or Debian 11/12.
- User wants a simple self-use proxy, not a public panel.
- Prefer direct Xray-core install over 3X-UI unless the user explicitly wants a panel.
- Secrets are never pasted into chat. The user fills `.secrets/vps-login.local.json`.

## Workflow

1. Create local secret template:

```json
{
  "host": "VPS_PUBLIC_IP",
  "port": 7798,
  "user": "root",
  "password": ""
}
```

2. Install a local Python virtualenv only if needed, then install `paramiko`.

3. Use `scripts/vps_ssh.py` to connect with the secret file. Run a read-only preflight:

```bash
whoami
cat /etc/os-release | grep PRETTY_NAME
uname -r
ss -lntp
ufw status verbose
df -h /
free -h
curl -4 -s https://api.ipify.org
```

Verify root access, SSH port, free port 443, disk/memory, and public IP.

4. Upload and run `scripts/install-xray-reality.sh` inside the SSH session. The standalone Windows app and its download instructions are at https://github.com/13517493830/vpscreat .

The script checks for existing services, installs Xray-core, configures VLESS Reality, preserves the session's SSH port in active UFW, verifies a proxied HTTPS request and writes `/root/xray-reality-client.env`.

5. Verify:

```bash
systemctl is-active xray
ufw status verbose
ss -lntp 'sport = :443'
```

6. Download `/root/xray-reality-client.env` to `.secrets/xray-reality-client.env`.

7. Run `scripts/render_mihomo_config.py` to generate `outputs/mihomo-client-<VPS_IP>.yaml`.

8. Final response must include:

- Path to generated YAML
- Clash Verge Rev download URL: `https://github.com/clash-verge-rev/clash-verge-rev/releases`
- Usage: import YAML, switch to Rule mode, enable system proxy or TUN
- Validation: `https://api.ipify.org` should show VPS IP
- Sensitive files warning

## Required Split Routing

Client config must use `mode: rule`.

Apply China/private direct rules before the final proxy fallback:

```yaml
- DOMAIN-SUFFIX,cn,DIRECT
- GEOSITE,private,DIRECT
- GEOSITE,cn,DIRECT
- GEOIP,CN,DIRECT,no-resolve
```

Foreign traffic should route through proxy:

```yaml
- GEOSITE,geolocation-!cn,PROXY
- MATCH,PROXY
```

If the user asks for special domains to force through the VPS, add those rules before China/private DIRECT rules. Example:

```yaml
- DOMAIN-SUFFIX,example.com,PROXY
```

## Failure Handling

- If SSH password automation is unavailable, ask the user to add an SSH public key or paste commands manually in their existing SSH session.
- If Xray starts but 443 is not shown by `ss`, cross-check with `lsof` because Xray may listen on IPv6 wildcard `*:443`.
- If `xray x25519` parsing fails, support both `PrivateKey:` and `Password (PublicKey):` output labels.
- If domestic sites fail, first confirm Clash Verge is in Rule mode, not Global mode.
