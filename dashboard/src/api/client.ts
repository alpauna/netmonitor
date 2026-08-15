export type AgentStatus = "online" | "offline";

export interface Agent {
  id: string;
  name: string;
  vlan_label: string;
  ip_address: string;
  iperf_port: number;
  status: AgentStatus;
  last_seen_at: string | null;
  interface_id: string | null;
  capabilities: string[];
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

export type DeviceKind = "server" | "switch" | "storage" | "other";

export interface Device {
  id: string;
  name: string;
  kind: DeviceKind;
  management_ip: string | null;
  notes: string | null;
  created_at: string;
  required_capability: string | null;
}

export interface DeviceQueryResult {
  id: string;
  operation: string;
  status: "ok" | "error";
  result: unknown;
  error_message: string | null;
  recorded_at: string;
}

export type InterfaceVlanMode = "access" | "tagged" | "native";

export interface Vlan {
  id: string;
  vlan_id: number;
  label: string;
  subnet_cidr: string | null;
  has_gateway: boolean;
  gateway_ip: string | null;
  notes: string | null;
}

export interface InterfaceVlanLink {
  id: string;
  vlan_id: string;
  mode: InterfaceVlanMode;
  vlan: Vlan;
}

export interface AgentSummary {
  id: string;
  name: string;
  status: AgentStatus;
}

export interface Interface {
  id: string;
  device_id: string;
  name: string;
  alias: string | null;
  parent_interface_id: string | null;
  mac_address: string | null;
  notes: string | null;
  vlan_links: InterfaceVlanLink[];
  agents: AgentSummary[];
}

export interface LinkEndpoint {
  id: string;
  name: string;
  alias: string | null;
  device_id: string;
  device_name: string;
}

export interface TopologyLink {
  id: string;
  interface_a: LinkEndpoint;
  interface_b: LinkEndpoint;
  notes: string | null;
  created_at: string;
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

  setAgentInterface: (id: string, interface_id: string | null) =>
    request<Agent>(`/api/agents/${id}`, { method: "PATCH", body: JSON.stringify({ interface_id }) }),

  listDevices: () => request<Device[]>("/api/topology/devices"),
  createDevice: (body: {
    name: string;
    kind: DeviceKind;
    management_ip?: string | null;
    notes?: string | null;
    required_capability?: string | null;
  }) => request<Device>("/api/topology/devices", { method: "POST", body: JSON.stringify(body) }),
  deleteDevice: (id: string) => request<void>(`/api/topology/devices/${id}`, { method: "DELETE" }),
  setDeviceCredentials: (id: string, credentials: Record<string, string>) =>
    request<void>(`/api/topology/devices/${id}/credentials`, { method: "PUT", body: JSON.stringify({ credentials }) }),
  queryDevice: (id: string, operation: string) =>
    request<void>(`/api/topology/devices/${id}/query`, { method: "POST", body: JSON.stringify({ operation }) }),
  listDeviceQueryResults: (id: string, operation?: string) =>
    request<DeviceQueryResult[]>(
      `/api/topology/devices/${id}/query-results${operation ? `?operation=${operation}` : ""}`
    ),

  listInterfaces: (deviceId?: string) =>
    request<Interface[]>(`/api/topology/interfaces${deviceId ? `?device_id=${deviceId}` : ""}`),
  createInterface: (body: {
    device_id: string;
    name: string;
    alias?: string | null;
    parent_interface_id?: string | null;
    mac_address?: string | null;
    notes?: string | null;
  }) => request<Interface>("/api/topology/interfaces", { method: "POST", body: JSON.stringify(body) }),
  deleteInterface: (id: string) => request<void>(`/api/topology/interfaces/${id}`, { method: "DELETE" }),
  attachVlan: (interfaceId: string, vlan_id: string, mode: InterfaceVlanMode) =>
    request<InterfaceVlanLink>(`/api/topology/interfaces/${interfaceId}/vlans`, {
      method: "POST",
      body: JSON.stringify({ vlan_id, mode }),
    }),
  detachVlan: (interfaceId: string, vlanId: string) =>
    request<void>(`/api/topology/interfaces/${interfaceId}/vlans/${vlanId}`, { method: "DELETE" }),

  listVlans: () => request<Vlan[]>("/api/topology/vlans"),
  createVlan: (body: {
    vlan_id: number;
    label: string;
    subnet_cidr?: string | null;
    has_gateway: boolean;
    gateway_ip?: string | null;
    notes?: string | null;
  }) => request<Vlan>("/api/topology/vlans", { method: "POST", body: JSON.stringify(body) }),
  deleteVlan: (id: string) => request<void>(`/api/topology/vlans/${id}`, { method: "DELETE" }),

  listLinks: () => request<TopologyLink[]>("/api/topology/links"),
  createLink: (body: { interface_a_id: string; interface_b_id: string; notes?: string | null }) =>
    request<TopologyLink>("/api/topology/links", { method: "POST", body: JSON.stringify(body) }),
  deleteLink: (id: string) => request<void>(`/api/topology/links/${id}`, { method: "DELETE" }),
};
