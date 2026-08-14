import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import PingMonitor
from app.ws_hub import hub


async def push_monitor_config(session: AsyncSession, agent_id: uuid.UUID) -> None:
    result = await session.execute(
        select(PingMonitor)
        .options(selectinload(PingMonitor.agent_a), selectinload(PingMonitor.agent_b))
        .where(
            PingMonitor.enabled.is_(True),
            or_(PingMonitor.agent_a_id == agent_id, PingMonitor.agent_b_id == agent_id),
        )
    )
    monitors = result.scalars().all()
    entries = [
        {
            "monitor_id": str(m.id),
            "peer_ip": (m.agent_b if m.agent_a_id == agent_id else m.agent_a).ip_address,
            "interval_seconds": m.interval_seconds,
        }
        for m in monitors
    ]
    await hub.send_to_agent(agent_id, {"type": "configure_monitors", "payload": {"monitors": entries}})


async def push_monitor_config_to_pair(session: AsyncSession, agent_a_id: uuid.UUID, agent_b_id: uuid.UUID) -> None:
    await push_monitor_config(session, agent_a_id)
    await push_monitor_config(session, agent_b_id)
