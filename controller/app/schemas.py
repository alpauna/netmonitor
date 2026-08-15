import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models import AgentStatus, DeviceKind, DeviceQueryStatus, InterfaceVlanMode, TestProtocol, TestStatus


class AgentRegister(BaseModel):
    name: str
    vlan_label: str = ""
    ip_address: str
    iperf_port: int = 5201
    capabilities: list[str] = []


class AgentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    vlan_label: str
    ip_address: str
    iperf_port: int
    status: AgentStatus
    last_seen_at: datetime | None
    interface_id: uuid.UUID | None
    capabilities: list[str]


class AgentInterfaceUpdate(BaseModel):
    interface_id: uuid.UUID | None


class ThroughputTestCreate(BaseModel):
    client_agent_id: uuid.UUID
    server_agent_id: uuid.UUID
    protocol: TestProtocol = TestProtocol.tcp
    streams: int = 1
    duration_seconds: int = 10
    scheduled_start_at: datetime | None = None


class ThroughputIntervalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    interval_start_s: float
    bandwidth_mbps: float
    retransmits: int | None


class ThroughputTestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    client_agent_id: uuid.UUID
    server_agent_id: uuid.UUID
    protocol: TestProtocol
    streams: int
    scheduled_start_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    duration_seconds: int
    status: TestStatus
    summary_mbps: float | None
    error_message: str | None
    created_at: datetime


class ThroughputTestDetailOut(ThroughputTestOut):
    intervals: list[ThroughputIntervalOut] = []


class PingMonitorCreate(BaseModel):
    agent_a_id: uuid.UUID
    agent_b_id: uuid.UUID
    interval_seconds: int = 5
    enabled: bool = True


class PingMonitorUpdate(BaseModel):
    enabled: bool | None = None
    interval_seconds: int | None = None


class PingMonitorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    agent_a_id: uuid.UUID
    agent_b_id: uuid.UUID
    enabled: bool
    interval_seconds: int


class PingResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    recorded_at: datetime
    rtt_ms: float | None
    packet_loss_pct: float


class VpnPeerCreate(BaseModel):
    name: str


class VpnPeerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    public_key: str
    overlay_ip: str
    created_at: datetime


class VpnPeerConfigOut(BaseModel):
    name: str
    overlay_ip: str
    wg_private_key: str
    wg_address: str
    wg_server_public_key: str
    wg_server_endpoint: str
    wg_allowed_ips: str


# -- Topology layer --


class DeviceCreate(BaseModel):
    name: str
    kind: DeviceKind = DeviceKind.server
    management_ip: str | None = None
    notes: str | None = None
    required_capability: str | None = None


class DeviceUpdate(BaseModel):
    name: str | None = None
    kind: DeviceKind | None = None
    management_ip: str | None = None
    notes: str | None = None
    required_capability: str | None = None


class DeviceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    kind: DeviceKind
    management_ip: str | None
    notes: str | None
    created_at: datetime
    required_capability: str | None
    # deliberately no `credentials` field -- never returned by a plain device read


class DeviceCredentialsUpdate(BaseModel):
    credentials: dict


class DeviceCredentialsOut(BaseModel):
    required_capability: str | None
    management_ip: str | None
    credentials: dict | None


class DeviceQueryCreate(BaseModel):
    operation: str


class DeviceQueryResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    operation: str
    status: DeviceQueryStatus
    result: dict | list | None
    error_message: str | None
    recorded_at: datetime


class AgentSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    status: AgentStatus


class InterfaceCreate(BaseModel):
    device_id: uuid.UUID
    name: str
    alias: str | None = None
    parent_interface_id: uuid.UUID | None = None
    mac_address: str | None = None
    notes: str | None = None


class InterfaceUpdate(BaseModel):
    name: str | None = None
    alias: str | None = None
    parent_interface_id: uuid.UUID | None = None
    mac_address: str | None = None
    notes: str | None = None


class VlanCreate(BaseModel):
    vlan_id: int
    label: str
    subnet_cidr: str | None = None
    has_gateway: bool = True
    gateway_ip: str | None = None
    notes: str | None = None


class VlanUpdate(BaseModel):
    label: str | None = None
    subnet_cidr: str | None = None
    has_gateway: bool | None = None
    gateway_ip: str | None = None
    notes: str | None = None


class VlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    vlan_id: int
    label: str
    subnet_cidr: str | None
    has_gateway: bool
    gateway_ip: str | None
    notes: str | None


class InterfaceVlanCreate(BaseModel):
    vlan_id: uuid.UUID
    mode: InterfaceVlanMode = InterfaceVlanMode.tagged


class InterfaceVlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    vlan_id: uuid.UUID
    mode: InterfaceVlanMode
    vlan: VlanOut


class InterfaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    device_id: uuid.UUID
    name: str
    alias: str | None
    parent_interface_id: uuid.UUID | None
    mac_address: str | None
    notes: str | None
    vlan_links: list[InterfaceVlanOut] = []
    agents: list[AgentSummaryOut] = []


class LinkCreate(BaseModel):
    interface_a_id: uuid.UUID
    interface_b_id: uuid.UUID
    notes: str | None = None


class LinkEndpointOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    alias: str | None
    device_id: uuid.UUID
    device_name: str


class LinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    interface_a: LinkEndpointOut
    interface_b: LinkEndpointOut
    notes: str | None
    created_at: datetime
