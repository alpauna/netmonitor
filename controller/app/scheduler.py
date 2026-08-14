import logging
from datetime import datetime, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from app.db import async_session
from app.models import Agent, AgentStatus, TestStatus, ThroughputTest
from app.ws_hub import hub

logger = logging.getLogger("netmonitor.scheduler")

scheduler = AsyncIOScheduler()


def schedule_test(test_id, run_date: datetime | None) -> None:
    from app.test_runner import run_test  # local import avoids a circular import at module load

    scheduler.add_job(
        run_test,
        trigger="date",
        run_date=run_date,
        args=[test_id],
        id=f"test-{test_id}",
        misfire_grace_time=None,
        replace_existing=True,
    )


async def reconcile_scheduled_tests() -> None:
    """On startup, re-arm scheduler jobs for tests that were still pending when the
    controller last stopped. Anything whose start time already passed is marked
    failed rather than silently run late."""
    now = datetime.now(timezone.utc)
    async with async_session() as session:
        result = await session.execute(select(ThroughputTest).where(ThroughputTest.status == TestStatus.scheduled))
        pending = result.scalars().all()
        for test in pending:
            run_date = test.scheduled_start_at
            if run_date is not None and run_date.tzinfo is None:
                run_date = run_date.replace(tzinfo=timezone.utc)
            if run_date is not None and run_date > now:
                schedule_test(test.id, run_date)
            else:
                test.status = TestStatus.failed
                test.error_message = "missed scheduled start (controller restarted)"
        await session.commit()


async def sweep_offline_agents(timeout_seconds: int) -> None:
    now = datetime.now(timezone.utc)
    async with async_session() as session:
        result = await session.execute(select(Agent).where(Agent.status == AgentStatus.online))
        agents = result.scalars().all()
        changed = []
        for agent in agents:
            connected = hub.is_agent_connected(agent.id)
            last_seen = agent.last_seen_at
            stale = last_seen is not None and (now - last_seen.replace(tzinfo=timezone.utc)).total_seconds() > timeout_seconds
            if not connected or stale:
                agent.status = AgentStatus.offline
                changed.append(agent)
        if changed:
            await session.commit()
            for agent in changed:
                await hub.broadcast_to_dashboards(
                    {"type": "agent_status", "payload": {"id": str(agent.id), "status": agent.status.value}}
                )
