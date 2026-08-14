#!/bin/sh
# Brings up wg0 as the WireGuard server for the agent overlay network.
# Generates a persistent keypair on first boot (kept in a volume so agents'
# configs stay valid across controller restarts) and always creates the
# interface -- the VPN overlay is a core feature, not optional, on the
# controller side.
set -e

KEY_DIR="${NETMONITOR_WG_KEY_DIR:-/data/wg}"
SUBNET="${NETMONITOR_WG_SUBNET_CIDR:-10.60.0.0/24}"
LISTEN_PORT="${NETMONITOR_WG_LISTEN_PORT:-51820}"

mkdir -p "$KEY_DIR"

if [ ! -f "$KEY_DIR/server.key" ]; then
  echo "[wg-up] generating controller WireGuard keypair"
  wg genkey | tee "$KEY_DIR/server.key" | wg pubkey > "$KEY_DIR/server.pub"
  chmod 600 "$KEY_DIR/server.key"
fi

SERVER_IP=$(python3 -c "import ipaddress,sys; n=ipaddress.ip_network(sys.argv[1], strict=False); print(next(n.hosts()))" "$SUBNET")
PREFIX=$(echo "$SUBNET" | cut -d/ -f2)

echo "[wg-up] bringing up wg0 as WireGuard server ($SERVER_IP/$PREFIX, udp $LISTEN_PORT)"

if ! ip link add dev wg0 type wireguard 2>/dev/null; then
  echo "[wg-up] kernel WireGuard module unavailable, falling back to wireguard-go (userspace)"
  wireguard-go wg0
fi

ip address add "$SERVER_IP/$PREFIX" dev wg0 2>/dev/null || true
wg set wg0 private-key "$KEY_DIR/server.key" listen-port "$LISTEN_PORT"
ip link set up dev wg0

if ! echo 1 > /proc/sys/net/ipv4/ip_forward 2>/dev/null; then
  echo "[wg-up] warning: could not enable ip_forward from inside the container -- run the docker host with"
  echo "        'sysctl net.ipv4.ip_forward=1' or add '--sysctl net.ipv4.ip_forward=1' to the controller service"
fi
iptables -C FORWARD -i wg0 -o wg0 -j ACCEPT 2>/dev/null || iptables -A FORWARD -i wg0 -o wg0 -j ACCEPT

exec "$@"
