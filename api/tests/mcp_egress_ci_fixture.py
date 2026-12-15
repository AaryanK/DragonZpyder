"""Disposable Linux CI relay and controlled TCP canaries.

NOT a production proxy: deliberately limited to a read-only, credential-free
qualification fixture on a dedicated veth. No production secrets are accepted.
"""
import http.server
import ipaddress
import select
import socket
import socketserver
import threading

PROXY_HOST = "10.231.72.1"
PROXY_PORT = 18443
CANARY_PORT = 18444
HOSTS = frozenset({"github.com", "api.github.com", "api.githubcopilot.com",
                   "gmailmcp.googleapis.com", "people.googleapis.com",
                   "docsmcp.googleapis.com", "sheetsmcp.googleapis.com",
                   "calendarmcp.googleapis.com", "drivemcp.googleapis.com", "mcp.consensus.app", "learn.microsoft.com"})


def public_addresses(host):
    answers = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not answers:
        raise OSError("no DNS answers")
    for family, _, _, _, address in answers:
        ip = ipaddress.ip_address(address[0])
        if (not ip.is_global or ip.is_multicast or ip.is_reserved
                or getattr(ip, "ipv4_mapped", None) is not None):
            raise OSError("non-public DNS answer")
        if family not in (socket.AF_INET, socket.AF_INET6):
            raise OSError("unsupported family")
    return answers


class Relay(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        # No request headers, credentials, or payloads in CI output.
        pass

    def do_CONNECT(self):
        host, sep, port = self.path.rpartition(":")
        if not sep or port != "443" or host not in HOSTS:
            self.send_error(403)
            return
        upstream = None
        try:
            for family, kind, proto, _, addr in public_addresses(host):
                candidate = socket.socket(family, kind, proto)
                candidate.settimeout(5)
                try:
                    candidate.connect(addr)  # pinned numeric address; no re-resolution
                except OSError:
                    candidate.close()
                    continue
                upstream = candidate
                break
            if upstream is None:
                raise OSError("upstream unavailable")
        except OSError:
            self.send_error(502)
            return
        with upstream:
            self.send_response_only(200, "Connection established")
            self.end_headers()
            self.close_connection = True
            peers = (self.connection, upstream)
            try:
                for _ in range(1024):
                    readable, _, _ = select.select(peers, [], [], 15)
                    if not readable:
                        return
                    for source in readable:
                        chunk = source.recv(65536)
                        if not chunk:
                            return
                        target = upstream if source is self.connection else self.connection
                        target.sendall(chunk)
            except OSError:
                return


class Canary(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.sendall(b"controlled-canary\n")


class V6Server(socketserver.ThreadingTCPServer):
    address_family = socket.AF_INET6


def main():
    servers = [
        socketserver.ThreadingTCPServer((PROXY_HOST, CANARY_PORT), Canary),
        socketserver.ThreadingTCPServer(("192.0.2.72", CANARY_PORT), Canary),
        V6Server(("fd42:72::1", CANARY_PORT), Canary),
        http.server.ThreadingHTTPServer((PROXY_HOST, PROXY_PORT), Relay),
    ]
    for server in servers[:-1]:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    print("controlled canaries and HTTPS relay ready", flush=True)
    servers[-1].serve_forever()


if __name__ == "__main__":
    main()
