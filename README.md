# NetMonitor

A self-hosted network monitor for testing throughput and latency between hosts
that live on different VLANs — iperf3-style bandwidth tests, wrapped in a web
dashboard, plus continuous ping monitoring, all running in Docker.

## How it fits together

- **Controller** — FastAPI app + Postgres. Owns the agent registry, schedules
  and records throughput tests, stores ping-monitor history, and hosts a
  WireGuard server so agents on VLANs that can't route to it (or to each
  other) directly can join an overlay network instead.
- **Agent** — deployed once per VLAN/host you want to test from. Every agent
  runs an `iperf3` server persistently *and* can be commanded to act as the
  `iperf3` client — there's no fixed "server" agent. You pick which agent
  plays which role for each test from the dashboard, so you can test a VLAN
  pair in either direction, or every direction, without redeploying anything.
  The controller itself never touches iperf3/ping traffic; it's purely
  orchestration and storage.
- **Dashboard** — React app (served by nginx) for managing agents, launching
  tests, watching results live, configuring ping monitors, and issuing
  WireGuard peers.

Agents connect **outbound** to the controller (normal for firewalled VLANs
that allow outbound but block unsolicited inbound). Test traffic (iperf3,
ping) flows directly between the two agents involved in a given test — either
over real routing if the VLANs already reach each other, or over the
WireGuard overlay if they don't.

## Running the controller stack

```
cp .env.example .env   # fill in WG_SERVER_ENDPOINT at minimum
docker compose up -d --build
```

This starts Postgres, the controller (API on :8000, WireGuard on :51820/udp),
and the dashboard (nginx on :80). Open `http://<this-host>/` for the
dashboard.

`WG_SERVER_ENDPOINT` must be a host:port that agents can actually reach —
your public IP or a DDNS name, plus the WireGuard port. This is only used if
you connect agents via the VPN overlay (see below); it's harmless to leave as
the placeholder if every agent can already reach the controller directly.

## Deploying an agent

Copy the `agent/` directory to the Docker host you want to test from (any
VLAN), then:

```
cp .env.example .env   # set CONTROLLER_URL and AGENT_NAME at minimum
docker compose up -d --build
```

Two ways an agent can reach the controller and its peers:

1. **Direct routing** — if this VLAN can already reach the controller and the
   other agents you want to test against, leave the `WG_*` variables blank.
   If it needs a real IP on the VLAN's own subnet (rather than a
   bridged/NATed docker address), uncomment `network_mode: host` in
   `agent/docker-compose.yml`.
2. **WireGuard overlay** — if this VLAN is isolated/firewalled from the
   controller or other VLANs, go to the dashboard's **VPN Peers** tab, add a
   peer named the same as this agent's `AGENT_NAME`, and paste the resulting
   config block into this agent's `.env`. The agent then reaches the
   controller and every other overlay-connected agent through the tunnel,
   using a stable `10.60.0.x` address, without needing any inter-VLAN routing
   to exist. Traffic between two overlay peers relays through the controller
   host, so a throughput test between two tunneled agents measures the
   tunnel's effective throughput, not raw local-network speed — that's often
   exactly the path you want to characterize when VLANs are firewalled apart.

Both the controller and agent containers need `NET_ADMIN` + `/dev/net/tun`
for WireGuard; this is already set in the provided compose files. WireGuard
falls back to a userspace implementation (`wireguard-go`) automatically if
the docker host's kernel doesn't have the `wireguard` module loaded, so this
should work on effectively any Docker host.

## Using it

1. **Agents** tab — confirm your agents show up online.
2. **New Test** tab — pick which agent is client and which is server for this
   run, protocol (TCP/UDP), parallel streams, duration, and optionally a
   future start time. Check "also run the reverse direction" to test both
   ways in one submission.
3. **Test History** tab — click a test to see its per-second bandwidth chart
   once it completes.
4. **Ping Monitors** tab — set up continuous latency/loss tracking between an
   agent pair; charts update live.
5. **VPN Peers** tab — manage WireGuard overlay peers for agents that need
   the tunnel.

## Deploying across a Proxmox cluster

This maps directly onto Proxmox: run the controller in one VM (anywhere —
management network is fine), and run one agent per VLAN/node pair you want a
vantage point on, each in its own guest attached to the bridge/VLAN you want
to measure.

- **Prefer a VM over an LXC container for agents**, if you can spare the
  resources. WireGuard needs `NET_ADMIN` and `/dev/net/tun`, and a plain VM
  running Docker gets these for free with no extra config — same as any other
  Docker host.
- **If you do use an unprivileged LXC container**, you must explicitly enable
  nesting and pass through the TUN device, or Docker/WireGuard inside it
  won't have the capabilities they need:
  ```
  # in the container's /etc/pve/lxc/<vmid>.conf on the Proxmox host
  features: nesting=1,keyctl=1
  lxc.cgroup2.devices.allow: c 10:200 rwm
  lxc.mount.entry: /dev/net/tun dev/net/tun none bind,create=file
  ```
  Then install Docker inside the container as usual.
- **VLAN attachment**: to have an agent actually sit "in" a given VLAN (for
  the direct-routing case, not the WireGuard overlay case), attach the
  VM/LXC's network interface to the right Proxmox bridge with that VLAN tag
  set on the interface (or on the bridge port), the same as you would for any
  other guest that needs to live on that VLAN. The agent container inside
  then either uses `network_mode: host` (VM) or the container's own interface
  (LXC) to inherit that VLAN-tagged address.
- Agents on VLANs you've deliberately firewalled off from the rest of the
  cluster are exactly the case the WireGuard overlay (VPN Peers tab) is for —
  no Proxmox-side routing changes needed, just outbound UDP to the
  controller's WireGuard port.

## Repo layout

```
controller/   FastAPI app, Postgres models, WireGuard server bootstrap
agent/        Agent process (iperf3 + ping runner) and its own compose file
dashboard/    React + Vite dashboard, built and served via nginx
docker-compose.yml   Controller stack (postgres + controller + dashboard)
```
