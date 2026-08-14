import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models import AgentStatus, TestProtocol, TestStatus


class AgentRegister(BaseModel):
    name: str
    vlan_label: str = ""
    ip_address: str
    iperf_port: int = 5201


class AgentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    vlan_label: str
    ip_address: str
    iperf_port: int
    status: AgentStatus
    last_seen_at: datetime | None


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
