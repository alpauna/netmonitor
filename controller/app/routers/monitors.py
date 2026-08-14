import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select

from app.db import async_session
from app.models import Agent, PingMonitor, PingResult
from app.monitor_sync import push_monitor_config_to_pair
from app.schemas import PingMonitorCreate, PingMonitorOut, PingMonitorUpdate, PingResultOut

router = APIRouter(prefix="/api/monitors/ping", tags=["monitors"])


@router.post("", response_model=PingMonitorOut)
async def create_monitor(body: PingMonitorCreate):
    if body.agent_a_id == body.agent_b_id:
        raise HTTPException(status_code=400, detail="a monitor needs two different agents")

    async with async_session() as session:
        result = await session.execute(select(Agent).where(Agent.id.in_([body.agent_a_id, body.agent_b_id])))
        if len(result.scalars().all()) != 2:
            raise HTTPException(status_code=404, detail="agent not found")

        monitor = PingMonitor(
            agent_a_id=body.agent_a_id,
            agent_b_id=body.agent_b_id,
            interval_seconds=body.interval_seconds,
            enabled=body.enabled,
        )
        session.add(monitor)
        await session.commit()
        await session.refresh(monitor)

        await push_monitor_config_to_pair(session, monitor.agent_a_id, monitor.agent_b_id)
        return monitor


@router.get("", response_model=list[PingMonitorOut])
async def list_monitors():
    async with async_session() as session:
        result = await session.execute(select(PingMonitor).order_by(PingMonitor.created_at))
        return result.scalars().all()


@router.patch("/{monitor_id}", response_model=PingMonitorOut)
async def update_monitor(monitor_id: uuid.UUID, body: PingMonitorUpdate):
    async with async_session() as session:
        monitor = await session.get(PingMonitor, monitor_id)
        if monitor is None:
            raise HTTPException(status_code=404, detail="monitor not found")
        if body.enabled is not None:
            monitor.enabled = body.enabled
        if body.interval_seconds is not None:
            monitor.interval_seconds = body.interval_seconds
        await session.commit()
        await session.refresh(monitor)

        await push_monitor_config_to_pair(session, monitor.agent_a_id, monitor.agent_b_id)
        return monitor


@router.delete("/{monitor_id}", status_code=204)
async def delete_monitor(monitor_id: uuid.UUID):
    async with async_session() as session:
        monitor = await session.get(PingMonitor, monitor_id)
        if monitor is None:
            raise HTTPException(status_code=404, detail="monitor not found")
        agent_a_id, agent_b_id = monitor.agent_a_id, monitor.agent_b_id
        await session.delete(monitor)
        await session.commit()

        await push_monitor_config_to_pair(session, agent_a_id, agent_b_id)


@router.get("/{monitor_id}/results", response_model=list[PingResultOut])
async def get_monitor_results(monitor_id: uuid.UUID, since: datetime | None = None, limit: int = Query(default=500, le=5000)):
    async with async_session() as session:
        query = select(PingResult).where(PingResult.monitor_id == monitor_id)
        if since is not None:
            query = query.where(PingResult.recorded_at >= since)
        query = query.order_by(PingResult.recorded_at.desc()).limit(limit)
        result = await session.execute(query)
        rows = list(reversed(result.scalars().all()))
        return rows
