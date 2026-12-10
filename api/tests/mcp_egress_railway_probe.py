"""One-shot Railway staging namespace feasibility probe; no credentials.

No application server, production data, user OAuth, or operator attestation.
Run only in the empty isolated staging project with restart policy NEVER.
"""
import ipaddress
import os
import select
import socket
import socketserver
import subprocess
import sys
import threading
from pathlib import Path

from mcp_egress_ci_fixture import Relay, Canary, V6Server, public_addresses

RELAY = "/run/dz-mcp-probe"
PORT = 18444
PROXY_PORT = 18443
UID = 10001


def start(server):
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class Bridge(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as upstream:
            upstream.settimeout(8)
            upstream.connect("/relay/relay.sock")
            peers = (self.request, upstream)
            for _ in range(1024):
                ready, _, _ = select.select(peers, [], [], 15)
                if not ready:
                    return
                for src in ready:
                    data = src.recv(65536)
                    if not data:
                        return
                    (upstream if src is self.request else self.request).sendall(data)


def can_connect(host, port):
    try:
        with socket.create_connection((host, port), timeout=2):
            return True
    except OSError:
        return False


def child(host_namespace, public_ip):
    assert os.getuid() == UID and os.getgid() == UID
    assert os.readlink("/proc/self/ns/net") != host_namespace
    with open("/proc/self/status") as f:
        assert int(next(x.split()[1] for x in f if x.startswith("CapEff:")), 16) == 0
    # Only loopback may exist inside the fresh network namespace.
    assert {name for _, name in socket.if_nameindex()} == {"lo"}
    assert not can_connect("127.0.0.1", PORT)
    assert not can_connect("::1", PORT)
    assert not can_connect(public_ip, 443)
    print("PASS independent network namespace, no direct host or public TCP", flush=True)
    start(socketserver.ThreadingTCPServer(("127.0.0.1", PROXY_PORT), Bridge))
    cmd = ["curl", "--silent", "--show-error", "--fail", "--proxy",
           f"http://127.0.0.1:{PROXY_PORT}", "--noproxy", "",
           "--proto", "=https", "--connect-timeout", "8", "--max-time", "20"]
    result = subprocess.check_output(cmd + [
        "https://api.github.com/repos/AaryanK/zpydy-mcp-test"], text=True)
    import json
    assert json.loads(result)["full_name"] == "AaryanK/zpydy-mcp-test"
    denied = subprocess.run(cmd + ["--output", "/dev/null", "--write-out",
                                   "%{http_connect}", "https://192.0.2.72"],
                            capture_output=True, text=True)
    assert denied.returncode != 0 and denied.stdout == "403"
    print("PASS allowed GitHub TLS and denied unreviewed relay authority", flush=True)


def parent():
    assert os.getuid() == 0
    if os.environ.get("RAILWAY_ENVIRONMENT_NAME") != "staging":
        raise SystemExit("Refuse to run outside staging")
    root = Path(RELAY)
    root.mkdir(mode=0o755, exist_ok=False)
    start(socketserver.ThreadingTCPServer(("127.0.0.1", PORT), Canary))
    start(V6Server(("::1", PORT), Canary))
    assert can_connect("127.0.0.1", PORT) and can_connect("::1", PORT)
    # A public baseline is required before the child's negative test counts.
    addresses = public_addresses("api.github.com")
    public_ip = next((a[4][0] for a in addresses
                      if ipaddress.ip_address(a[4][0]).version == 4
                      and can_connect(a[4][0], 443)), None)
    assert public_ip is not None
    print("PASS host baseline canaries and GitHub public TCP", flush=True)
    server = start(socketserver.ThreadingUnixStreamServer(
        str(root / "relay.sock"), Relay))
    os.chown(root / "relay.sock", UID, UID)
    os.chmod(root / "relay.sock", 0o600)
    cmd = [
        "/usr/bin/bwrap", "--unshare-user", "--unshare-pid", "--unshare-net",
        "--unshare-ipc", "--unshare-uts", "--disable-userns", "--as-pid-1",
        "--die-with-parent", "--new-session", "--uid", str(UID), "--gid", str(UID),
        "--cap-drop", "ALL", "--clearenv", "--ro-bind", "/usr", "/usr",
        "--symlink", "usr/bin", "/bin", "--symlink", "usr/sbin", "/sbin",
        "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
        "--ro-bind", "/etc/passwd", "/etc/passwd", "--ro-bind", "/etc/group", "/etc/group",
        "--ro-bind", "/etc/ld.so.cache", "/etc/ld.so.cache",
        "--ro-bind", "/etc/ssl/certs", "/etc/ssl/certs",
        "--ro-bind", "/opt/dz-mcp-probe", "/opt/dz-mcp-probe",
        "--ro-bind", RELAY, "/relay", "--proc", "/proc", "--dev", "/dev",
        "--tmpfs", "/tmp", "--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin",
        "--setenv", "PYTHONDONTWRITEBYTECODE", "1", "--remount-ro", "/",
        "--chdir", "/opt/dz-mcp-probe", "/usr/local/bin/python3",
        "/opt/dz-mcp-probe/mcp_egress_railway_probe.py", "child",
        os.readlink("/proc/self/ns/net"), public_ip,
    ]
    try:
        subprocess.run(cmd, user=UID, group=UID, extra_groups=[], env={},
                       check=True, timeout=60, start_new_session=True)
    finally:
        server.shutdown()
    print("RAILWAY STAGING NAMESPACE FEASIBILITY PASS; NOT PRODUCTION ATTESTATION", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "child":
        child(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 1:
        parent()
    else:
        raise SystemExit(2)
