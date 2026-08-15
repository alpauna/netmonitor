import logging
import uuid

from sqlalchemy import select

from app.db import async_session
from app.models import Agent, AgentStatus, Device, DeviceQueryResult, DeviceQueryStatus
from app.ws_hub import hub

logger = logging.getLogger("netmonitor.device_query")


def _serialize(row: DeviceQueryResult) -> dict:
    return {
        "id": str(row.id),
        "device_id": str(row.device_id),
        "operation": row.operation,
        "status": row.status.value,
        "result": row.result,
        "error_message": row.error_message,
        "recorded_at": row.recorded_at.isoformat(),
    }


async def _store_and_broadcast(session, device_id: uuid.UUID, operation: str, status: DeviceQueryStatus, result=None, error_message=None) -> None:
    row = DeviceQueryResult(
        device_id=device_id, operation=operation, status=status, result=result, error_message=error_message
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    await hub.broadcast_to_dashboards({"type": "device_query_result", "payload": _serialize(row)})


async def run_query(device_id: uuid.UUID, operation: str) -> None:
    async with async_session() as session:
        device = await session.get(Device, device_id)
        if device is None:
            logger.warning("run_query: device %s not found", device_id)
            return

        if not device.required_capability:
            await _store_and_broadcast(
                session, device_id, operation, DeviceQueryStatus.error, error_message="device has no required_capability set"
            )
            return

        result = await session.execute(
            select(Agent).where(Agent.status == AgentStatus.online)
        )
        agent = next(
            (
                a
                for a in result.scalars().all()
                if device.required_capability in (a.capabilities or []) and hub.is_agent_connected(a.id)
            ),
            None,
        )
        if agent is None:
            await _store_and_broadcast(
                session,
                device_id,
                operation,
                DeviceQueryStatus.error,
                error_message=f"no connected agent with capability '{device.required_capability}'",
            )
            return

        sent = await hub.send_to_agent(
            agent.id,
            {
                "type": "query_device",
                "payload": {
                    "query_id": str(uuid.uuid4()),
                    "device_id": str(device.id),
                    "target_ip": device.management_ip,
                    "operation": operation,
                    "credentials": device.credentials or {},
                },
            },
        )
        if not sent:
            await _store_and_broadcast(
                session, device_id, operation, DeviceQueryStatus.error, error_message="agent disconnected before the command could be sent"
            )


async def handle_result(payload: dict) -> None:
    device_id = payload.get("device_id")
    operation = payload.get("operation")
    if not device_id or not operation:
        logger.warning("device_query_result missing device_id/operation: %s", payload)
        return

    async with async_session() as session:
        status = DeviceQueryStatus.ok if payload.get("status") == "ok" else DeviceQueryStatus.error
        await _store_and_broadcast(
            session,
            uuid.UUID(device_id),
            operation,
            status,
            result=payload.get("result"),
            error_message=payload.get("error_message"),
        )
