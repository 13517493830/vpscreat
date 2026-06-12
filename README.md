# vpscreat

Codex skill for creating a self-use VPS proxy.

It starts from VPS SSH login details stored in a local config file, installs Xray VLESS Reality on the VPS, verifies the service, and generates a Clash Verge / Mihomo YAML profile.

## What It Builds

- Server: Xray-core, VLESS + Reality, TCP 443
- Client: Clash Verge / Mihomo YAML
- Routing: China/private traffic direct, foreign traffic through the VPS

## Install In Codex

Ask Codex:

```text
Install the vpscreat skill from GitHub:
<GITHUB_REPO_URL>
```

Or, if using the skill installer script directly:

```bash
python scripts/install-skill-from-github.py --url <GITHUB_REPO_URL>/tree/main/vpscreat
```

Restart Codex after installation.

## Use

Create a local secret file in your project:

```text
.secrets/vps-login.local.json
```

Example:

```json
{
  "host": "VPS_PUBLIC_IP",
  "port": 7798,
  "user": "root",
  "password": "SSH_PASSWORD"
}
```

Then ask Codex:

```text
Use vpscreat to build my VPS proxy from .secrets/vps-login.local.json.
```

Codex will generate:

```text
outputs/mihomo-client-<VPS_IP>.yaml
```

Import that YAML into Clash Verge Rev, switch to Rule mode, and enable system proxy or TUN.

Clash Verge Rev download:

```text
https://github.com/clash-verge-rev/clash-verge-rev/releases
```

## Security

Do not commit `.secrets/`, generated client configs, or VPS credentials.

