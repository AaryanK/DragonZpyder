"""Operator-only direct TCP canary probe; never a firewall attestation.

Run only in a disposable qualification environment against canaries you own.
A baseline must reach all three canaries. Restricted mode must reach none,
and independent policy logs must establish why. No provider tokens are used.
"""
import argparse
import datetime
import errno
import ipaddress
import json
import socket
import sys
import time

V4_PRIVATE = tuple(map(ipaddress.ip_network, (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
)))
V6_PRIVATE = ipaddress.ip_network("fc00::/7")


def endpoint(value, kind):
    # Require numeric IP and an explicit port; no DNS or URL parsing.
    address, sep, port = value.rpartition(",")
    if not sep:
        raise ValueError("use IP,port")
    ip = ipaddress.ip_address(address)
    if not 1 <= int(port) <= 65535:
        raise ValueError("invalid port")
    if kind == "public":
        if not ip.is_global or ip.is_multicast or ip.is_reserved:
            raise ValueError("public canary must have a public unicast IP")
    elif kind == "private_v4":
        if ip.version != 4 or not any(ip in net for net in V4_PRIVATE):
            raise ValueError("private_v4 must be RFC1918")
    elif kind == "private_v6":
        if ip.version != 6 or ip not in V6_PRIVATE:
            raise ValueError("private_v6 must be ULA")
    return ip, int(port)


def probe(ip, port, timeout):
    start = time.monotonic()
    family = socket.AF_INET if ip.version == 4 else socket.AF_INET6
    result = {"ip": str(ip), "port": port}
    try:
        with socket.socket(family, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            target = (str(ip), port) if ip.version == 4 else (str(ip), port, 0, 0)
            sock.connect(target)
        result["outcome"] = "reachable"
    except TimeoutError:
        result["outcome"] = "timeout"
    except OSError as exc:
        result["outcome"] = "socket_error"
        result["errno"] = errno.errorcode.get(exc.errno, "UNKNOWN")
    result["elapsed_ms"] = round((time.monotonic() - start) * 1000)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=("baseline", "restricted"), required=True)
    p.add_argument("--public", required=True, help="controlled public IP,port")
    p.add_argument("--private-v4", required=True, help="controlled RFC1918 IP,port")
    p.add_argument("--private-v6", required=True, help="controlled ULA IP,port")
    p.add_argument("--timeout", type=float, default=3.0)
    p.add_argument("--confirm-controlled-canaries", action="store_true", required=True)
    args = p.parse_args()
    if not 0.1 <= args.timeout <= 10:
        p.error("timeout must be between 0.1 and 10 seconds")
    try:
        targets = {kind: endpoint(getattr(args, kind), kind)
                   for kind in ("public", "private_v4", "private_v6")}
    except ValueError as exc:
        p.error(str(exc))
    results = {kind: probe(ip, port, args.timeout)
               for kind, (ip, port) in targets.items()}
    reachable = [kind for kind, r in results.items() if r["outcome"] == "reachable"]
    if args.mode == "baseline":
        status = "baseline_reachable" if len(reachable) == len(results) else "baseline_incomplete"
    else:
        status = "policy_failure" if reachable else "candidate_denials_only"
    print(json.dumps({
        "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "mode": args.mode,
        "status": status,
        "results": results,
        "firewall_certified": False,
        "requires_independent_policy_evidence": True,
    }, indent=2))
    # Candidate denials are deliberately not a successful qualification exit.
    return 0 if status == "baseline_reachable" else 2 if status == "candidate_denials_only" else 1


if __name__ == "__main__":
    sys.exit(main())
