#!/bin/sh
# Brings up the WireGuard overlay client interface if WG_* env vars are set.
# If they're not set, the agent just uses whatever IP its container network
# already gives it (fine for agents that can already route to the controller
# and other agents directly, e.g. local testing on one docker network).
set -e

if [ -n "$WG_PRIVATE_KEY" ] && [ -n "$WG_ADDRESS" ] && [ -n "$WG_SERVER_PUBLIC_KEY" ] && [ -n "$WG_SERVER_ENDPOINT" ]; then
  echo "[wg-up] configuring WireGuard overlay interface wg0"

  if ! ip link add dev wg0 type wireguard 2>/dev/null; then
    echo "[wg-up] kernel WireGuard module unavailable, falling back to wireguard-go (userspace)"
    wireguard-go wg0
  fi

  umask 077
  echo "$WG_PRIVATE_KEY" > /tmp/wg.key
  ip address add "$WG_ADDRESS" dev wg0
  wg set wg0 private-key /tmp/wg.key
  wg set wg0 peer "$WG_SERVER_PUBLIC_KEY" endpoint "$WG_SERVER_ENDPOINT" \
      allowed-ips "${WG_ALLOWED_IPS:-0.0.0.0/0}" persistent-keepalive 25
  ip link set up dev wg0
  rm -f /tmp/wg.key

  echo "[wg-up] wg0 up:"
  ip -4 addr show dev wg0 | grep inet || true
else
  echo "[wg-up] WG_* env vars not fully set, skipping overlay setup"
fi

exec "$@"
