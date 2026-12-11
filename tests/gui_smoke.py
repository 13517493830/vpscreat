"""Exercise the real form against an SSH fixture on loopback, with disposable credentials."""
import argparse
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

import paramiko

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from vpscreat_gui import VERSION, render, save_profile


class Core(unittest.TestCase):
    def test_short_id_and_files(self):
        params = dict(VPS_IP="192.0.2.1", PORT="443", UUID="12345678-1234-4123-8123-123456789abc",
                      PUBLIC_KEY="A"*43, SHORT_ID="0000000000000001", SERVER_NAME="example.org")
        output = render(params)
        self.assertIn('short-id: "0000000000000001"', output)
        self.assertLess(output.index("GEOSITE,cn,DIRECT"), output.index("MATCH,PROXY"))
        with tempfile.TemporaryDirectory() as folder:
            dest = save_profile(Path(folder), params["VPS_IP"], output)
            self.assertEqual(save_profile(Path(folder), params["VPS_IP"], output), dest)
            self.assertNotEqual(save_profile(Path(folder), params["VPS_IP"], output + "\n"), dest)
            self.assertEqual(dest.read_text(encoding="utf-8"), output)


class Session(paramiko.ServerInterface):
    def __init__(self, valid, probe_port):
        self.valid, self.probe_port = valid, probe_port

    def get_allowed_auths(self, username):
        return "password"

    def check_auth_password(self, username, password):
        print(f"fixture received login, expected user={username == 'root'}, expected password={password == 'sampleonly'}", flush=True)
        if self.valid and (username, password) == ("root", "sampleonly"):
            return paramiko.AUTH_SUCCESSFUL
        return paramiko.AUTH_FAILED

    def check_channel_request(self, kind, chanid):
        return paramiko.OPEN_SUCCEEDED if kind == "session" else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

    def check_channel_exec_request(self, channel, command):
        def reply():
            if b"install-release.sh" in command and b"SSH_CONNECTION" in command:
                payload = "VPSCREAT_STAGE preflight\nVPSCREAT_STAGE ready\n"
            elif b"cat /root/xray-reality-client.env" in command:
                payload = (f"PORT={self.probe_port}\nUUID=12345678-1234-4123-8123-123456789abc\n"
                           f"PUBLIC_KEY={'A'*43}\nSHORT_ID=0000000000000001\nSERVER_NAME=example.org\n")
            else:
                payload = ""
            time.sleep(.15)
            channel.sendall(payload.encode())
            channel.send_exit_status(0 if payload else 1)
            channel.close()
        threading.Thread(target=reply, daemon=True).start()
        return True


def wait_for(check, timeout=30):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = check()
        if value:
            return value
        time.sleep(.1)
    raise RuntimeError("Timed out waiting for " + repr(check))


def gui_check(exe=None):
    import tkinter as tk
    from vpscreat_gui import Window

    with tempfile.TemporaryDirectory(prefix="中文 VPS ") as name, socket.socket() as ssh, socket.socket() as probe:
        folder = Path(name)
        ssh.bind(("127.0.0.1", 0))
        ssh.listen()
        probe.bind(("127.0.0.1", 0))
        probe.listen()
        key = paramiko.RSAKey.generate(2048)
        host, port = ssh.getsockname()
        keys = paramiko.HostKeys()
        keys.add(f"[{host}]:{port}", key.get_name(), key)
        (folder / ".ssh").mkdir()
        keys.save(str(folder / ".ssh/known_hosts"))
        def serve():
            for valid in (False, True):
                try:
                    client, _ = ssh.accept()
                except OSError:
                    return
                with paramiko.Transport(client) as transport:
                    transport.add_server_key(key)
                    transport.start_server(server=Session(valid, probe.getsockname()[1]))
                    channels = []
                    while transport.is_active():
                        channel = transport.accept(.2)
                        if channel:
                            channels.append(channel)
        threading.Thread(target=serve, daemon=True).start()
        target = folder / "outputs/mihomo-client-127.0.0.1.yaml"
        if not exe:
            os.environ["USERPROFILE"] = str(folder)
            os.chdir(folder)
            root = tk.Tk()
            form = Window(root)
            root.update()
            form.entries[0].insert(0, host)
            form.entries[1].delete(0, "end")
            form.entries[1].insert(0, str(port))
            def try_form():
                form.entries[3].insert(0, "sampleonly")
                form.button.invoke()
                wait_for(lambda: (root.update() or not form.button.instate(["disabled"])))
            try_form()
            assert "登录失败" in form.status.get() and not target.exists()
            try_form()
            assert form.result == target, form.status.get()
            root.destroy()
        else:
            appdir = folder / "独立 程序"
            appdir.mkdir()
            app = Path(shutil.copy2(exe, appdir))
            env = dict(os.environ, USERPROFILE=str(folder), PATH=os.environ["SystemRoot"] + r"\System32")
            with subprocess.Popen([app, "--check-window", str(port)], cwd=folder, env=env) as proc:
                try:
                    proc.wait(25)
                    assert proc.returncode == 0 and target.is_file(), "Packaged GUI did not generate its profile"
                except subprocess.TimeoutExpired:
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
                    raise
        assert 'short-id: "0000000000000001"' in target.read_text(encoding="utf-8")
        os.chdir(ROOT)
        print("GUI failure/retry/success and output verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", type=Path)
    parser.add_argument("--core", action="store_true")
    args = parser.parse_args()
    if args.core:
        unittest.main(argv=[sys.argv[0]])
    else:
        gui_check(args.exe)
