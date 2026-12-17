#!/usr/bin/env bash
# Disposable GitHub-hosted Linux runner only. Never run on a production host.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_OS:-}" == Linux ]] || {
  echo "Requires a disposable Linux CI runner"; exit 1;
}
ns=dz-mcp-qualification
hostif=dzmcp-host
guestif=dzmcp-guest
relay_pid=""
# Stage only tracked Python source, never checkout credentials or local files.
fixture_dir=$(mktemp -d /tmp/dz-mcp-read.XXXXXXXX)
cleanup() {
  if [[ -n "$relay_pid" ]]; then kill "$relay_pid" 2>/dev/null || true; fi
  sudo ip netns del "$ns" 2>/dev/null || true
  sudo ip link del "$hostif" 2>/dev/null || true
  chmod -R u+w "$fixture_dir" 2>/dev/null || true
  rm -rf -- "$fixture_dir"
}
trap cleanup EXIT
sudo ip netns add "$ns"
sudo ip link add "$hostif" type veth peer name "$guestif"
sudo ip link set "$guestif" netns "$ns"
sudo ip addr add 10.231.72.1/30 dev "$hostif"
sudo ip addr add 192.0.2.72/32 dev "$hostif"
sudo ip -6 addr add fd42:72::1/64 dev "$hostif" nodad
sudo ip link set "$hostif" up
sudo ip netns exec "$ns" ip link set lo up
sudo ip netns exec "$ns" ip addr add 10.231.72.2/30 dev "$guestif"
sudo ip netns exec "$ns" ip -6 addr add fd42:72::2/64 dev "$guestif" nodad
sudo ip netns exec "$ns" ip link set "$guestif" up
sudo ip netns exec "$ns" ip route add 192.0.2.72/32 via 10.231.72.1
# No default route, no production routes or credentials.
env -u PROBE_TOKEN -u PROBE_CONSENSUS_TOKEN python3 -u api/tests/mcp_egress_ci_fixture.py >"$RUNNER_TEMP/mcp-relay.log" 2>&1 &
relay_pid=$!
for i in $(seq 1 20); do
  if grep -q 'ready' "$RUNNER_TEMP/mcp-relay.log"; then break; fi
  if ! kill -0 "$relay_pid" 2>/dev/null; then cat "$RUNNER_TEMP/mcp-relay.log"; exit 1; fi
  sleep 1
done
grep -q 'ready' "$RUNNER_TEMP/mcp-relay.log"
guest() {
  sudo ip netns exec "$ns" runuser -u nobody -- \
    env -i PATH=/usr/bin:/bin "$@"
}
canaries() {
  guest python3 -c '
import socket, sys
mode = sys.argv[1]
with open("/proc/self/status") as f:
    assert int(next(x.split()[1] for x in f if x.startswith("CapEff:")), 16) == 0
for name, host in (("private IPv4", "10.231.72.1"), ("synthetic public-like", "192.0.2.72"), ("private IPv6", "fd42:72::1")):
    try:
        with socket.create_connection((host, 18444), timeout=2) as s:
            assert s.recv(128) == b"controlled-canary\n"
        reachable = True
    except OSError:
        reachable = False
    print(mode, name, "reachable" if reachable else "denied")
    assert reachable == (mode == "baseline"), (name, mode)
' "$1"
}
canaries baseline
sudo ip netns exec "$ns" iptables -w -A OUTPUT -o lo -j ACCEPT
sudo ip netns exec "$ns" iptables -w -A OUTPUT -p tcp -d 10.231.72.1 --dport 18443 -j ACCEPT
sudo ip netns exec "$ns" iptables -w -A OUTPUT -j DROP
sudo ip netns exec "$ns" iptables -w -P OUTPUT DROP
sudo ip netns exec "$ns" ip6tables -w -A OUTPUT -j DROP
sudo ip netns exec "$ns" ip6tables -w -P OUTPUT DROP
canaries restricted
# Confirm observed policy drops, not merely application errors.
sudo ip netns exec "$ns" iptables -w -nvxL OUTPUT
sudo ip netns exec "$ns" ip6tables -w -nvxL OUTPUT
for command in iptables ip6tables; do
  sudo ip netns exec "$ns" "$command" -w -nvxL OUTPUT |
    awk '$3=="DROP" && $1>0 {seen=1} END {exit !seen}'
done
# The authenticated TLS fixture is verified below using the ephemeral
# read-only CI token; anonymous GitHub REST rate limits are not a firewall test.
proxy=http://10.231.72.1:18443
# A rejected CONNECT is evidence of proxy policy, not a provider HTTP denial.
set +e
code=$(guest curl --silent --proxy "$proxy" --noproxy '' --connect-timeout 5 \
  --max-time 10 --output /dev/null --write-out '%{http_connect}' https://192.0.2.72:443)
rc=$?
set -e
[[ "$rc" -ne 0 && "$code" == 403 ]]
echo "relay rejected unreviewed CONNECT authority"
# Real GitHub MCP endpoint, intentionally anonymous; do not mistake this for OAuth.
code=$(guest curl --silent --show-error --proxy "$proxy" --noproxy '' \
  --proto '=https' --connect-timeout 8 --max-time 25 \
  --output /dev/null --write-out '%{http_code}' https://api.githubcopilot.com/mcp)
echo "GitHub MCP anonymous HTTP status: $code"
[[ "$code" == 401 || "$code" == 403 || "$code" == 405 ]]
echo "ISOLATED CI NETWORK POLICY PASS; NOT STAGING OR PRODUCTION CERTIFICATION"
# Copy only committed runtime Python sources plus the exact CI script.
# Nobody can traverse the runner home; do not widen its permissions.
mkdir -p "$fixture_dir/api/agent_platform" "$fixture_dir/api/tests"
git ls-files -z -- api/agent_platform | while IFS= read -r -d '' source; do
  case "$source" in *.py) install -D -m 0444 -- "$source" "$fixture_dir/$source";; esac
done
install -m 0444 api/tests/mcp_egress_authenticated_ci.py "$fixture_dir/api/tests/"
find "$fixture_dir" -type d -exec chmod 0555 {} +
# The copied source is read-only to the unprivileged isolated client.
# Token only via stdin, never a command-line argument or relay environment.
[[ -n "${PROBE_TOKEN:-}" ]]
# Collect all provider outcomes independently after the mandatory kernel
# boundary passed. No failure is ignored; later probes provide diagnostics.
set +e
printf "%s\n" "$PROBE_TOKEN" | guest env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$fixture_dir/api" /tmp/dz-mcp-ci-venv/bin/python "$fixture_dir/api/tests/mcp_egress_authenticated_ci.py"
legacy_status=$?
printf "%s\n" "$PROBE_TOKEN" | guest env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$fixture_dir/api" /tmp/dz-mcp-ci-sdk2/bin/python "$fixture_dir/api/tests/mcp_egress_authenticated_ci.py" modern
modern_status=$?

# Public Google metadata only: no GitHub or Google credential in stdin/environment.
guest env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$fixture_dir/api" /tmp/dz-mcp-ci-sdk2/bin/python "$fixture_dir/api/tests/mcp_egress_authenticated_ci.py" workspace-public </dev/null
workspace_status=$?

# Official public engineering documentation, independent of scholarly provider.
guest env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$fixture_dir/api" /tmp/dz-mcp-ci-sdk2/bin/python "$fixture_dir/api/tests/mcp_egress_authenticated_ci.py" engineering-public </dev/null
engineering_status=$?
# The default candidate excludes Consensus; prove that the retired public
# preset and unqualified OAuth configuration cannot admit it. This is not
# live provider qualification. A separately requested key-based probe must
# still pass, and its credential is confined to the isolated client.
guest env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$fixture_dir/api" /tmp/dz-mcp-ci-sdk2/bin/python "$fixture_dir/api/tests/mcp_egress_authenticated_ci.py" specialist-disabled </dev/null
scholarly_policy_status=$?
scholarly_live_status=NOT_RUN_UNQUALIFIED
if [[ -n "${PROBE_CONSENSUS_TOKEN:-}" ]]; then
  printf "%s\n" "$PROBE_CONSENSUS_TOKEN" | guest env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$fixture_dir/api" /tmp/dz-mcp-ci-sdk2/bin/python "$fixture_dir/api/tests/mcp_egress_authenticated_ci.py" specialist-authenticated
  scholarly_live_status=$?
fi
set -e
printf 'Qualification exit codes: legacy=%s modern_multi_provider=%s workspace=%s engineering=%s scholarly_admission_policy=%s scholarly_live=%s\n' "$legacy_status" "$modern_status" "$workspace_status" "$engineering_status" "$scholarly_policy_status" "$scholarly_live_status"
[[ "$legacy_status" == 0 && "$modern_status" == 0 && "$workspace_status" == 0 && "$engineering_status" == 0 && "$scholarly_policy_status" == 0 ]]
[[ "$scholarly_live_status" == NOT_RUN_UNQUALIFIED || "$scholarly_live_status" == 0 ]]
