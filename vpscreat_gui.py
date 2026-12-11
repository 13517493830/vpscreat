import base64
import hashlib
import ipaddress
import os
from pathlib import Path
import queue
import shlex
import socket
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser

import paramiko
from vpscreat.scripts.render_mihomo_config import render


VERSION = "1.0.0"
INSTALLER = Path(__file__).parent / "vpscreat/scripts/install-xray-reality.sh"
CLASH = "https://github.com/clash-verge-rev/clash-verge-rev/releases/latest"
STAGES = {"preflight": "正在检查服务器和端口…", "install": "正在服务器安装 Xray，可能需要几分钟…",
          "configure": "正在生成节点并启动服务…", "verify": "正在验证 Reality 握手和 HTTPS 代理请求…",
          "ready": "正在检查代理端口并生成 YAML…"}
ERRORS = {"privilege": "请使用 root 或具有免密 sudo 权限的账号。",
          "ssh_port": "无法确认 SSH 实际监听端口。", "os": "需要 Ubuntu 22.04/24.04 或 Debian 11/12 和 systemd。",
          "busy": "已有搭建任务正在运行。", "changed": "已有节点的配置或状态已变化，请先检查服务器。",
          "existing": "服务器已有 Xray 或面板配置，已停止安装。", "occupied": "服务器的 TCP 443 已被占用。",
          "keys": "服务器生成节点密钥失败。", "service": "Xray 未能正常监听代理端口。",
          "handshake": "节点已保存，代理 HTTPS 自检失败。请检查 VPS 出站网络和 Reality 目标连通性后重试。"}


class ConfirmHost(paramiko.MissingHostKeyPolicy):
    def __init__(self, ask):
        self.ask = ask

    def missing_host_key(self, client, hostname, key):
        digest = base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip("=")
        if not self.ask(hostname, "SHA256:" + digest):
            raise ValueError("已取消连接。")


def save_profile(directory, host, content):
    directory.mkdir(parents=True, exist_ok=True)
    dest = directory / f"mihomo-client-{host}.yaml"
    with tempfile.NamedTemporaryFile(dir=directory, delete=False, mode="w", encoding="utf-8") as tmp:
        staged = Path(tmp.name)
        try:
            tmp.write(content)
        except BaseException:
            tmp.close()
            staged.unlink(missing_ok=True)
            raise
    try:
        if dest.exists() and dest.read_bytes() != staged.read_bytes():
            dest = dest.with_stem(f"{dest.stem}-{staged.name}")
        os.replace(staged, dest)
    finally:
        staged.unlink(missing_ok=True)
    return dest


def deploy(host, port, user, password, directory, progress, ask):
    host = str(ipaddress.IPv4Address(host))
    with paramiko.SSHClient() as client:
        client.load_system_host_keys()
        client.set_missing_host_key_policy(ConfirmHost(ask))
        client.connect(host, port, user, password, timeout=12, auth_timeout=20, banner_timeout=15,
                       allow_agent=False, look_for_keys=False)
        script = INSTALLER.read_text(encoding="utf-8")
        cmd = ('p=${SSH_CONNECTION##* }; if [ "$(id -u)" = 0 ]; then s=""; '
               'elif sudo -n true 2>/dev/null; then s="sudo -n"; '
               'else echo "VPSCREAT_ERROR privilege"; exit 1; fi; '
               'exec $s bash -c ' + shlex.quote(script) + ' vpscreat "$p"')
        stage = "preflight"
        transport = client.get_transport()
        with transport.open_session(timeout=15) as channel:
            channel.set_combine_stderr(True)
            channel.settimeout(600)
            channel.exec_command(cmd)
            channel.shutdown_write()
            with channel.makefile("rb") as stream:
                for raw in stream:
                    line = raw.decode("utf-8", "replace").strip()
                    if line.startswith("VPSCREAT_ERROR "):
                        raise ValueError(ERRORS.get(line.split()[-1], "服务器预检失败。"))
                    if line.startswith("VPSCREAT_STAGE "):
                        stage = line.split()[-1]
                        progress(STAGES.get(stage, "正在安装…"))
            if channel.recv_exit_status() or stage != "ready":
                raise ValueError(f"服务器步骤 {stage} 未完成。请检查软件源、GitHub 连通性及 Xray 服务。")
        _, out, _ = client.exec_command(
            'if [ "$(id -u)" = 0 ]; then cat /root/xray-reality-client.env; '
            'else sudo -n cat /root/xray-reality-client.env; fi', timeout=15)
        data = dict(line.split("=", 1) for line in out.read(8192).decode().splitlines() if "=" in line)
        if out.channel.recv_exit_status() or not data.get("PUBLIC_KEY"):
            raise ValueError("未能读取节点参数。请检查服务器上的客户端参数文件。")
    data["VPS_IP"] = host
    content = render(data)
    try:
        with socket.create_connection((host, int(data["PORT"])), timeout=12):
            pass
    except OSError as exc:
        raise ValueError("服务已启动，本机连接 TCP 443 失败。请在云安全组放行后重试。") from exc
    return save_profile(directory, host, content)


class Window:
    def __init__(self, root):
        self.root = root
        root.title(f"VPS 代理搭建 · {VERSION}")
        frame = ttk.Frame(root, padding=18)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(1, weight=1)
        self.entries = []
        for row, (label, default) in enumerate([("VPS IPv4", ""), ("SSH 端口", "22"),
                                               ("用户名", "root"), ("密码", "")]):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", padx=(0, 16))
            entry = ttk.Entry(frame, width=40, show="*" if row == 3 else "")
            entry.insert(0, default)
            entry.grid(row=row, column=1, pady=4, sticky="ew")
            self.entries.append(entry)
        self.button = ttk.Button(frame, text="开始搭建", command=self.start)
        self.button.grid(row=4, column=1, sticky="e", pady=8)
        self.status = tk.StringVar(value="填写 VPS 服务商提供的 SSH 登录信息。")
        ttk.Label(frame, textvariable=self.status, wraplength=440).grid(row=5, columnspan=2, sticky="w")
        self.folder = ttk.Button(frame, text="打开配置目录", command=lambda: os.startfile(self.result.parent))
        self.folder.grid(row=6, column=0, sticky="w", pady=(12, 0))
        self.folder.state(["disabled"])
        ttk.Button(frame, text="下载 Clash Verge Rev", command=lambda: webbrowser.open(CLASH)).grid(
            row=6, column=1, sticky="e", pady=(12, 0))
        self.events = queue.Queue()
        self.result = None
        root.bind("<Return>", lambda _: self.start())
        self.entries[0].focus_set()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        root.after(100, self.poll)

    def close(self):
        if self.button.instate(["disabled"]):
            messagebox.showinfo("正在搭建", "请等当前任务结束后关闭窗口。", parent=self.root)
        else:
            self.root.destroy()

    def start(self):
        if self.button.instate(["disabled"]):
            return
        host, port, user, password = (entry.get() for entry in self.entries)
        try:
            host = str(ipaddress.IPv4Address(host.strip()))
            port = int(port)
            if not 1 <= port <= 65535 or not user.strip() or not password:
                raise ValueError
        except ValueError:
            self.status.set("请填写有效的 IPv4、SSH 端口（1–65535）、用户名和密码。")
            return
        self.entries[3].delete(0, "end")
        for widget in [self.button, self.folder, *self.entries]:
            widget.state(["disabled"])
        self.status.set("正在连接 SSH…")
        threading.Thread(target=self.work, args=(host, port, user.strip(), password), daemon=True).start()

    def work(self, host, port, user, password):
        def ask(name, fingerprint):
            answer = queue.Queue()
            self.events.put(("confirm", (name, fingerprint, answer)))
            return answer.get()
        try:
            result = deploy(host, port, user, password, Path.cwd() / "outputs",
                            lambda value: self.events.put(("progress", value)), ask)
            self.events.put(("done", result))
        except paramiko.AuthenticationException:
            self.events.put(("error", "SSH 登录失败，请检查用户名、密码和密码登录权限。"))
        except paramiko.BadHostKeyException:
            self.events.put(("error", "服务器主机密钥与本机记录不符，请在服务商控制台核对。"))
        except (ValueError, KeyError, OSError, paramiko.SSHException) as exc:
            self.events.put(("error", str(exc)))
        except Exception as exc:
            self.events.put(("error", f"搭建中断（{type(exc).__name__}）。"))

    def poll(self):
        while not self.events.empty():
            kind, value = self.events.get()
            if kind == "confirm":
                name, fingerprint, answer = value
                answer.put(messagebox.askyesno("核对 SSH 主机指纹",
                    f"{name}\n{fingerprint}\n\n请与 VPS 控制台上的 SSH 主机指纹核对。确认连接？",
                    default="no", parent=self.root))
            elif kind == "progress":
                self.status.set(value)
            else:
                for widget in [self.button, *self.entries]:
                    widget.state(["!disabled"])
                if kind == "done":
                    self.result = value
                    self.folder.state(["!disabled"])
                    self.status.set(f"配置已生成：{value}\n在 Clash Verge 导入此文件 → 选择规则模式 → 开启系统代理。")
                else:
                    self.status.set(value)
                    self.entries[3].focus_set()
        self.root.after(100, self.poll)


if __name__ == "__main__":
    app = tk.Tk()
    form = Window(app)
    if sys.argv[1:2] == ["--check-window"]:
        # Reproducible offline acceptance: submit the real form to a loopback fixture twice.
        port = str(int(sys.argv[2]))
        form.entries[0].insert(0, "127.0.0.1")
        form.entries[1].delete(0, "end")
        form.entries[1].insert(0, port)
        def submit_sample():
            form.entries[3].insert(0, "sampleonly")
            form.button.invoke()
        def retry_sample():
            if form.result:
                app.destroy()
                return
            elif "SSH 登录失败" in form.status.get():
                submit_sample()
            elif not form.button.instate(["disabled"]):
                app.destroy()
                return
            app.after(150, retry_sample)
        app.after(150, submit_sample)
        app.after(350, retry_sample)
    app.mainloop()
