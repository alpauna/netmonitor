import enum
import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Enum, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


class AgentStatus(str, enum.Enum):
    online = "online"
    offline = "offline"


class Agent(Base):
    __tablename__ = "agents"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String, unique=True, index=True)
    vlan_label: Mapped[str] = mapped_column(String, default="")
    ip_address: Mapped[str] = mapped_column(String, default="")
    iperf_port: Mapped[int] = mapped_column(Integer, default=5201)
    status: Mapped[AgentStatus] = mapped_column(Enum(AgentStatus), default=AgentStatus.offline)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    interface_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("interfaces.id", ondelete="SET NULL"), nullable=True
    )
    capabilities: Mapped[list[str]] = mapped_column(JSON, default=list)

    interface: Mapped["Interface | None"] = relationship()


class TestProtocol(str, enum.Enum):
    tcp = "tcp"
    udp = "udp"


class TestStatus(str, enum.Enum):
    scheduled = "scheduled"
    running = "running"
    completed = "completed"
    failed = "failed"


class ThroughputTest(Base):
    __tablename__ = "throughput_tests"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    client_agent_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agents.id"))
    server_agent_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agents.id"))
    protocol: Mapped[TestProtocol] = mapped_column(Enum(TestProtocol), default=TestProtocol.tcp)
    streams: Mapped[int] = mapped_column(Integer, default=1)
    scheduled_start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=10)
    status: Mapped[TestStatus] = mapped_column(Enum(TestStatus), default=TestStatus.scheduled)
    summary_mbps: Mapped[float | None] = mapped_column(Float, nullable=True)
    raw_result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    client_agent: Mapped["Agent"] = relationship(foreign_keys=[client_agent_id])
    server_agent: Mapped["Agent"] = relationship(foreign_keys=[server_agent_id])
    intervals: Mapped[list["ThroughputTestInterval"]] = relationship(
        back_populates="test", cascade="all, delete-orphan", order_by="ThroughputTestInterval.interval_start_s"
    )


class ThroughputTestInterval(Base):
    __tablename__ = "throughput_test_intervals"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    test_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("throughput_tests.id", ondelete="CASCADE"))
    interval_start_s: Mapped[float] = mapped_column(Float)
    bandwidth_mbps: Mapped[float] = mapped_column(Float)
    retransmits: Mapped[int | None] = mapped_column(Integer, nullable=True)

    test: Mapped["ThroughputTest"] = relationship(back_populates="intervals")


class PingMonitor(Base):
    __tablename__ = "ping_monitors"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    agent_a_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agents.id"))
    agent_b_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agents.id"))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    interval_seconds: Mapped[int] = mapped_column(Integer, default=5)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    agent_a: Mapped["Agent"] = relationship(foreign_keys=[agent_a_id])
    agent_b: Mapped["Agent"] = relationship(foreign_keys=[agent_b_id])


class VpnPeer(Base):
    __tablename__ = "vpn_peers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String, unique=True, index=True)
    public_key: Mapped[str] = mapped_column(String, unique=True)
    private_key: Mapped[str] = mapped_column(String)
    overlay_ip: Mapped[str] = mapped_column(String, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class PingResult(Base):
    __tablename__ = "ping_results"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    monitor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ping_monitors.id", ondelete="CASCADE"))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, index=True)
    rtt_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    packet_loss_pct: Mapped[float] = mapped_column(Float, default=0.0)


# -- Topology layer: devices, interfaces, VLANs, and the links between them --


class DeviceKind(str, enum.Enum):
    server = "server"
    switch = "switch"
    storage = "storage"
    other = "other"


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String, unique=True, index=True)
    kind: Mapped[DeviceKind] = mapped_column(Enum(DeviceKind), default=DeviceKind.server)
    management_ip: Mapped[str | None] = mapped_column(String, nullable=True)
    notes: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    required_capability: Mapped[str | None] = mapped_column(String, nullable=True)
    credentials: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    interfaces: Mapped[list["Interface"]] = relationship(back_populates="device", cascade="all, delete-orphan")


class Interface(Base):
    __tablename__ = "interfaces"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String)
    alias: Mapped[str | None] = mapped_column(String, nullable=True)
    parent_interface_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("interfaces.id", ondelete="SET NULL"), nullable=True
    )
    mac_address: Mapped[str | None] = mapped_column(String, nullable=True)
    notes: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    device: Mapped["Device"] = relationship(back_populates="interfaces")
    parent_interface: Mapped["Interface | None"] = relationship(remote_side=[id])
    vlan_links: Mapped[list["InterfaceVlan"]] = relationship(
        back_populates="interface", cascade="all, delete-orphan"
    )
    agents: Mapped[list["Agent"]] = relationship(viewonly=True)


class Vlan(Base):
    __tablename__ = "vlans"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    vlan_id: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    label: Mapped[str] = mapped_column(String)
    subnet_cidr: Mapped[str | None] = mapped_column(String, nullable=True)
    has_gateway: Mapped[bool] = mapped_column(Boolean, default=True)
    gateway_ip: Mapped[str | None] = mapped_column(String, nullable=True)
    notes: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)


class InterfaceVlanMode(str, enum.Enum):
    access = "access"
    tagged = "tagged"
    native = "native"


class InterfaceVlan(Base):
    __tablename__ = "interface_vlans"
    __table_args__ = (UniqueConstraint("interface_id", "vlan_id", name="uq_interface_vlan"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    interface_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("interfaces.id", ondelete="CASCADE"))
    vlan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("vlans.id", ondelete="CASCADE"))
    mode: Mapped[InterfaceVlanMode] = mapped_column(Enum(InterfaceVlanMode), default=InterfaceVlanMode.tagged)

    interface: Mapped["Interface"] = relationship(back_populates="vlan_links")
    vlan: Mapped["Vlan"] = relationship()


class Link(Base):
    __tablename__ = "links"
    __table_args__ = (UniqueConstraint("interface_a_id", "interface_b_id", name="uq_link_pair"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    interface_a_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("interfaces.id", ondelete="CASCADE"))
    interface_b_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("interfaces.id", ondelete="CASCADE"))
    notes: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    interface_a: Mapped["Interface"] = relationship(foreign_keys=[interface_a_id])
    interface_b: Mapped["Interface"] = relationship(foreign_keys=[interface_b_id])


class DeviceQueryStatus(str, enum.Enum):
    ok = "ok"
    error = "error"


class DeviceQueryResult(Base):
    __tablename__ = "device_query_results"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    device_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    operation: Mapped[str] = mapped_column(String)
    status: Mapped[DeviceQueryStatus] = mapped_column(Enum(DeviceQueryStatus))
    result: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(String, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, index=True)
