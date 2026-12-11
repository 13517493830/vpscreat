# vpscreat · VPS 代理搭建

在 Windows x64 上打开一个窗口，填写 VPS 登录信息，取得可直接导入 Clash Verge Rev 的 YAML。默认国内及局域网 TCP 直连，国外 TCP 走 VPS，境外 UDP 拒绝。使用方式适用于独立电脑和装有 Codex 的电脑。

## 发给 Codex

> 请按 https://github.com/13517493830/vpscreat 的 README，在当前 Windows 项目下载并启动搭建工具，让我在本机窗口填写 VPS 登录信息。完成后告诉我 YAML 在哪里、如何导入。

Codex 在用户项目下执行以下 PowerShell。下载来源为本仓库的 GitHub Release。窗口单独打开，启动后交给用户填写。当前目录需有写权限。

```powershell
$ErrorActionPreference = 'Stop'
$project = (Get-Location).Path
$release = Invoke-RestMethod 'https://api.github.com/repos/13517493830/vpscreat/releases/latest'
$asset = @($release.assets | Where-Object name -eq 'vpscreat.exe')[0]
if (!$asset -or $asset.digest -notmatch '^sha256:[0-9a-f]{64}$') { throw '未取得可校验的 Windows 发布包' }
$bin = Join-Path $project ('.vpscreat/' + $release.tag_name)
New-Item -ItemType Directory -Force -Path $bin | Out-Null
$exe = Join-Path $bin 'vpscreat.exe'
Invoke-WebRequest -UseBasicParsing $asset.browser_download_url -OutFile $exe
if (('sha256:' + (Get-FileHash $exe -Algorithm SHA256).Hash) -ne $asset.digest) { throw '下载文件校验失败' }
Start-Process -FilePath $exe -WorkingDirectory $project
```

也可以从 [Releases](https://github.com/13517493830/vpscreat/releases/latest) 下载 `vpscreat.exe`，放到自己可写的文件夹后双击。

## 填表和导入

1. 填入 VPS 公网 IPv4、SSH 端口、用户名和密码，点 **开始搭建**。支持新装 Ubuntu 22.04/24.04 或 Debian 11/12，需 root 或有免密 sudo 权限的账号。服务商需允许公网 TCP 443 和实际 SSH 端口。SSH 登录密码只在进程内使用。
2. 首次连接时，用服务商控制台核对 SSH 主机指纹。工具预检占用、安装 Xray、在服务器上通过节点发起 HTTPS 请求，并从本机检查公网 TCP 443。窗口显示成功后点 **打开配置目录**。输出在工作目录的 `outputs/mihomo-client-<IP>.yaml`。这个文件含节点凭据，请私下保管。
3. 安装 [Clash Verge Rev](https://github.com/clash-verge-rev/clash-verge-rev/releases/latest)，在「订阅/配置」导入本地 YAML，选中配置，切到「规则」，打开「系统代理」。用浏览器访问 [出口 IP 检查](https://api.ipify.org)，再到 Clash 的连接记录确认国内站点命中 `DIRECT`。

防火墙已启用时，安装器添加实际 SSH 监听端口与代理端口的 UFW 允许规则。发现已有代理配置或端口占用时会提示原因。本版本部署的节点支持重新导出，重复运行会核验原配置并复用凭据。若安装中断并留下不完整服务，请先查看服务器的 `journalctl -u xray`。

## 源码与构建

Windows 构建使用 Python 3.14 x64。在仓库根目录执行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\build.ps1
```

GUI 入口为 `vpscreat_gui.py`。安装器固定 [Xray-install 提交](https://github.com/XTLS/Xray-install/tree/9d3ad49a3294d4c1d042f1fb6a16360b4d1befd1) 和 [Xray-core v26.11.9](https://github.com/XTLS/Xray-core/releases/tag/v26.11.9)。原 skill 入口仍位于 [vpscreat/](vpscreat/)。
