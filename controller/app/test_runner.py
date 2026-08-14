import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db import async_session
from app.models import ThroughputTest, ThroughputTestInterval, TestStatus
from app.ws_hub import hub

logger = logging.getLogger("netmonitor.test_runner")


def _serialize(test: ThroughputTest) -> dict:
    return {
        "id": str(test.id),
        "client_agent_id": str(test.client_agent_id),
        "server_agent_id": str(test.server_agent_id),
        "protocol": test.protocol.value,
        "streams": test.streams,
        "duration_seconds": test.duration_seconds,
        "status": test.status.value,
        "summary_mbps": test.summary_mbps,
        "error_message": test.error_message,
        "started_at": test.started_at.isoformat() if test.started_at else None,
        "completed_at": test.completed_at.isoformat() if test.completed_at else None,
    }


async def _broadcast_test_updated(test: ThroughputTest) -> None:
    await hub.broadcast_to_dashboards({"type": "test_updated", "payload": _serialize(test)})


async def run_test(test_id: uuid.UUID) -> None:
    async with async_session() as session:
        result = await session.execute(
            select(ThroughputTest)
            .options(selectinload(ThroughputTest.client_agent), selectinload(ThroughputTest.server_agent))
            .where(ThroughputTest.id == test_id)
        )
        test = result.scalar_one_or_none()
        if test is None:
            logger.warning("run_test: test %s not found", test_id)
            return

        client = test.client_agent
        server = test.server_agent

        if not hub.is_agent_connected(client.id) or not hub.is_agent_connected(server.id):
            test.status = TestStatus.failed
            test.error_message = "client or server agent is not currently connected"
            await session.commit()
            await _broadcast_test_updated(test)
            return

        test.status = TestStatus.running
        test.started_at = datetime.now(timezone.utc)
        await session.commit()
        await _broadcast_test_updated(test)

        sent = await hub.send_to_agent(
            client.id,
            {
                "type": "run_throughput_test",
                "payload": {
                    "test_id": str(test.id),
                    "target_ip": server.ip_address,
                    "target_port": server.iperf_port,
                    "protocol": test.protocol.value,
                    "streams": test.streams,
                    "duration_seconds": test.duration_seconds,
                },
            },
        )
        if not sent:
            test.status = TestStatus.failed
            test.error_message = "client agent disconnected before the command could be sent"
            await session.commit()
            await _broadcast_test_updated(test)


async def handle_result(payload: dict) -> None:
    test_id = payload.get("test_id")
    if not test_id:
        logger.warning("throughput_result missing test_id: %s", payload)
        return

    async with async_session() as session:
        result = await session.execute(select(ThroughputTest).where(ThroughputTest.id == uuid.UUID(test_id)))
        test = result.scalar_one_or_none()
        if test is None:
            logger.warning("handle_result: test %s not found", test_id)
            return

        status = payload.get("status", "failed")
        test.status = TestStatus.completed if status == "completed" else TestStatus.failed
        test.summary_mbps = payload.get("summary_mbps")
        test.raw_result = payload.get("raw_result")
        test.error_message = payload.get("error_message")
        test.completed_at = datetime.now(timezone.utc)

        for interval in payload.get("intervals", []):
            session.add(
                ThroughputTestInterval(
                    test_id=test.id,
                    interval_start_s=interval["interval_start_s"],
                    bandwidth_mbps=interval["bandwidth_mbps"],
                    retransmits=interval.get("retransmits"),
                )
            )

        await session.commit()
        await _broadcast_test_updated(test)
