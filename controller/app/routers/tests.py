import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db import async_session
from app.models import Agent, ThroughputTest
from app.scheduler import schedule_test
from app.schemas import ThroughputTestCreate, ThroughputTestDetailOut, ThroughputTestOut

router = APIRouter(prefix="/api/tests/throughput", tags=["tests"])


@router.post("", response_model=ThroughputTestOut)
async def create_test(body: ThroughputTestCreate):
    if body.client_agent_id == body.server_agent_id:
        raise HTTPException(status_code=400, detail="client and server must be different agents")

    async with async_session() as session:
        result = await session.execute(
            select(Agent).where(Agent.id.in_([body.client_agent_id, body.server_agent_id]))
        )
        found = result.scalars().all()
        if len(found) != 2:
            raise HTTPException(status_code=404, detail="client or server agent not found")

        test = ThroughputTest(
            client_agent_id=body.client_agent_id,
            server_agent_id=body.server_agent_id,
            protocol=body.protocol,
            streams=body.streams,
            duration_seconds=body.duration_seconds,
            scheduled_start_at=body.scheduled_start_at,
        )
        session.add(test)
        await session.commit()
        await session.refresh(test)

        run_date = body.scheduled_start_at or datetime.now(timezone.utc)
        schedule_test(test.id, run_date)

        return test


@router.get("", response_model=list[ThroughputTestOut])
async def list_tests():
    async with async_session() as session:
        result = await session.execute(select(ThroughputTest).order_by(ThroughputTest.created_at.desc()).limit(100))
        return result.scalars().all()


@router.get("/{test_id}", response_model=ThroughputTestDetailOut)
async def get_test(test_id: uuid.UUID):
    async with async_session() as session:
        result = await session.execute(
            select(ThroughputTest).options(selectinload(ThroughputTest.intervals)).where(ThroughputTest.id == test_id)
        )
        test = result.scalar_one_or_none()
        if test is None:
            raise HTTPException(status_code=404, detail="test not found")
        return test
