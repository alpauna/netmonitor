import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app import device_query, test_runner
from app.db import async_session
from app.models import Agent, AgentStatus
from app.monitor_sync import push_monitor_config
from app.schemas import AgentInterfaceUpdate, AgentOut, AgentRegister
from app.ws_hub import hub

logger = logging.getLogger("netmonitor.agents")

router = APIRouter(prefix="/api/agents", tags=["agents"])
ws_router = APIRouter()


@router.post("/register", response_model=AgentOut)
async def register_agent(body: AgentRegister):
    async with async_session() as session:
        result = await session.execute(select(Agent).where(Agent.name == body.name))
        agent = result.scalar_one_or_none()
        if agent is None:
            agent = Agent(name=body.name)
            session.add(agent)
        agent.vlan_label = body.vlan_label
        agent.ip_address = body.ip_address
        agent.iperf_port = body.iperf_port
        agent.capabilities = body.capabilities
        await session.commit()
        await session.refresh(agent)
        return agent


@router.get("", response_model=list[AgentOut])
async def list_agents():
    async with async_session() as session:
        result = await session.execute(select(Agent).order_by(Agent.name))
        return result.scalars().all()


@router.patch("/{agent_id}", response_model=AgentOut)
async def update_agent_interface(agent_id: uuid.UUID, body: AgentInterfaceUpdate):
    from app.models import Interface

    async with async_session() as session:
        agent = await session.get(Agent, agent_id)
        if agent is None:
            raise HTTPException(status_code=404, detail="agent not found")
        if body.interface_id is not None:
            iface = await session.get(Interface, body.interface_id)
            if iface is None:
                raise HTTPException(status_code=404, detail="interface not found")
        agent.interface_id = body.interface_id
        await session.commit()
        await session.refresh(agent)
        return agent


async def _set_agent_status(agent_id: uuid.UUID, status: AgentStatus, touch_last_seen: bool) -> None:
    async with async_session() as session:
        agent = await session.get(Agent, agent_id)
        if agent is None:
            return
        agent.status = status
        if touch_last_seen:
            agent.last_seen_at = datetime.now(timezone.utc)
        await session.commit()
        await hub.broadcast_to_dashboards(
            {"type": "agent_status", "payload": {"id": str(agent.id), "status": agent.status.value}}
        )


@ws_router.websocket("/ws/agent/{agent_id}")
async def agent_ws(websocket: WebSocket, agent_id: uuid.UUID):
    async with async_session() as session:
        agent = await session.get(Agent, agent_id)
        if agent is None:
            await websocket.close(code=4404)
            return

    await websocket.accept()
    hub.register_agent(agent_id, websocket)
    await _set_agent_status(agent_id, AgentStatus.online, touch_last_seen=True)

    async with async_session() as session:
        await push_monitor_config(session, agent_id)

    try:
        while True:
            message = await websocket.receive_json()
            msg_type = message.get("type")
            payload = message.get("payload", {})

            if msg_type == "heartbeat":
                async with async_session() as session:
                    agent = await session.get(Agent, agent_id)
                    if agent is not None:
                        agent.last_seen_at = datetime.now(timezone.utc)
                        await session.commit()
            elif msg_type == "throughput_result":
                await test_runner.handle_result(payload)
            elif msg_type == "ping_result":
                await _store_ping_result(agent_id, payload)
            elif msg_type == "device_query_result":
                await device_query.handle_result(payload)
            else:
                logger.warning("agent %s sent unknown message type %s", agent_id, msg_type)
    except WebSocketDisconnect:
        pass
    finally:
        hub.unregister_agent(agent_id)
        await _set_agent_status(agent_id, AgentStatus.offline, touch_last_seen=False)


async def _store_ping_result(agent_id: uuid.UUID, payload: dict) -> None:
    from app.models import PingResult

    async with async_session() as session:
        result = PingResult(
            monitor_id=uuid.UUID(payload["monitor_id"]),
            rtt_ms=payload.get("rtt_ms"),
            packet_loss_pct=payload.get("packet_loss_pct", 0.0),
        )
        session.add(result)
        await session.commit()
        await session.refresh(result)
        await hub.broadcast_to_dashboards(
            {
                "type": "ping_result",
                "payload": {
                    "monitor_id": str(result.monitor_id),
                    "recorded_at": result.recorded_at.isoformat(),
                    "rtt_ms": result.rtt_ms,
                    "packet_loss_pct": result.packet_loss_pct,
                },
            }
        )
