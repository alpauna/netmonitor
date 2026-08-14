export type AgentStatus = "online" | "offline";

export interface Agent {
  id: string;
  name: string;
  vlan_label: string;
  ip_address: string;
  iperf_port: number;
  status: AgentStatus;
  last_seen_at: string | null;
}

export interface ThroughputInterval {
  interval_start_s: number;
  bandwidth_mbps: number;
  retransmits: number | null;
}

export type TestStatus = "scheduled" | "running" | "completed" | "failed";

export interface ThroughputTest {
  id: string;
  client_agent_id: string;
  server_agent_id: string;
  protocol: "tcp" | "udp";
  streams: number;
  duration_seconds: number;
  scheduled_start_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  status: TestStatus;
  summary_mbps: number | null;
  error_message: string | null;
  created_at: string;
}

export interface ThroughputTestDetail extends ThroughputTest {
  intervals: ThroughputInterval[];
}

export interface PingMonitor {
  id: string;
  agent_a_id: string;
  agent_b_id: string;
  enabled: boolean;
  interval_seconds: number;
}

export interface PingResult {
  recorded_at: string;
  rtt_ms: number | null;
  packet_loss_pct: number;
}

export interface VpnPeer {
  id: string;
  name: string;
  public_key: string;
  overlay_ip: string;
  created_at: string;
}

export interface VpnPeerConfig {
  name: string;
  overlay_ip: string;
  wg_private_key: string;
  wg_address: string;
  wg_server_public_key: string;
  wg_server_endpoint: string;
  wg_allowed_ips: string;
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`${res.status} ${res.statusText}: ${body}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

export const api = {
  listAgents: () => request<Agent[]>("/api/agents"),

  listTests: () => request<ThroughputTest[]>("/api/tests/throughput"),
  getTest: (id: string) => request<ThroughputTestDetail>(`/api/tests/throughput/${id}`),
  createTest: (body: {
    client_agent_id: string;
    server_agent_id: string;
    protocol: "tcp" | "udp";
    streams: number;
    duration_seconds: number;
    scheduled_start_at?: string | null;
  }) => request<ThroughputTest>("/api/tests/throughput", { method: "POST", body: JSON.stringify(body) }),

  listMonitors: () => request<PingMonitor[]>("/api/monitors/ping"),
  createMonitor: (body: { agent_a_id: string; agent_b_id: string; interval_seconds: number; enabled: boolean }) =>
    request<PingMonitor>("/api/monitors/ping", { method: "POST", body: JSON.stringify(body) }),
  updateMonitor: (id: string, body: { enabled?: boolean; interval_seconds?: number }) =>
    request<PingMonitor>(`/api/monitors/ping/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteMonitor: (id: string) => request<void>(`/api/monitors/ping/${id}`, { method: "DELETE" }),
  getMonitorResults: (id: string, sinceIso?: string) =>
    request<PingResult[]>(`/api/monitors/ping/${id}/results${sinceIso ? `?since=${encodeURIComponent(sinceIso)}` : ""}`),

  listVpnPeers: () => request<VpnPeer[]>("/api/vpn/peers"),
  createVpnPeer: (name: string) => request<VpnPeer>("/api/vpn/peers", { method: "POST", body: JSON.stringify({ name }) }),
  getVpnPeerConfig: (id: string) => request<VpnPeerConfig>(`/api/vpn/peers/${id}/config`),
  revokeVpnPeer: (id: string) => request<void>(`/api/vpn/peers/${id}`, { method: "DELETE" }),
};
