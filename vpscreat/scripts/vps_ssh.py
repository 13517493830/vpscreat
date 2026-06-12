import argparse
import json
import pathlib
import sys

import paramiko


ROOT = pathlib.Path.cwd()
LOGIN_FILE = ROOT / ".secrets" / "vps-login.local.json"


def load_login():
    data = json.loads(LOGIN_FILE.read_text(encoding="utf-8"))
    missing = [key for key in ("host", "port", "user", "password") if not data.get(key)]
    if missing:
        raise SystemExit(f"Missing fields in {LOGIN_FILE}: {', '.join(missing)}")
    return data


def connect():
    data = load_login()
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(
        hostname=data["host"],
        port=int(data["port"]),
        username=data["user"],
        password=data["password"],
        timeout=15,
        banner_timeout=15,
        auth_timeout=15,
        look_for_keys=False,
        allow_agent=False,
    )
    return client


def write_text(stream, text):
    stream.buffer.write(text.encode(stream.encoding or "utf-8", errors="replace"))


def run_command(command):
    with connect() as client:
        _, stdout, stderr = client.exec_command(command, get_pty=False)
        out = stdout.read().decode("utf-8", errors="replace")
        err = stderr.read().decode("utf-8", errors="replace")
        code = stdout.channel.recv_exit_status()
    if out:
        write_text(sys.stdout, out)
    if err:
        write_text(sys.stderr, err)
    return code


def put_file(local_path, remote_path):
    with connect() as client:
        with client.open_sftp() as sftp:
            sftp.put(local_path, remote_path)
    print(f"uploaded {local_path} -> {remote_path}")
    return 0


def get_file(remote_path, local_path):
    local = pathlib.Path(local_path)
    local.parent.mkdir(parents=True, exist_ok=True)
    with connect() as client:
        with client.open_sftp() as sftp:
            sftp.get(remote_path, str(local))
    print(f"downloaded {remote_path} -> {local}")
    return 0


def main():
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="action", required=True)

    run_parser = subparsers.add_parser("run")
    run_parser.add_argument("command", nargs=argparse.REMAINDER)

    put_parser = subparsers.add_parser("put")
    put_parser.add_argument("local_path")
    put_parser.add_argument("remote_path")

    get_parser = subparsers.add_parser("get")
    get_parser.add_argument("remote_path")
    get_parser.add_argument("local_path")

    args = parser.parse_args()
    if args.action == "run":
        raise SystemExit(run_command(" ".join(args.command)))
    if args.action == "put":
        raise SystemExit(put_file(args.local_path, args.remote_path))
    if args.action == "get":
        raise SystemExit(get_file(args.remote_path, args.local_path))


if __name__ == "__main__":
    main()
