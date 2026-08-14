import enum
import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Enum, Float, ForeignKey, Integer, String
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
