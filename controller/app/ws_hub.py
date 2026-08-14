import uuid
from typing import Any

from fastapi import WebSocket


class WSHub:
    """Tracks live agent and dashboard websocket connections and fans out messages."""

    def __init__(self) -> None:
        self._agents: dict[uuid.UUID, WebSocket] = {}
        self._dashboards: set[WebSocket] = set()

    # -- agents --

    def register_agent(self, agent_id: uuid.UUID, ws: WebSocket) -> None:
        self._agents[agent_id] = ws

    def unregister_agent(self, agent_id: uuid.UUID) -> None:
        self._agents.pop(agent_id, None)

    def is_agent_connected(self, agent_id: uuid.UUID) -> bool:
        return agent_id in self._agents

    async def send_to_agent(self, agent_id: uuid.UUID, message: dict[str, Any]) -> bool:
        ws = self._agents.get(agent_id)
        if ws is None:
            return False
        await ws.send_json(message)
        return True

    # -- dashboards --

    def register_dashboard(self, ws: WebSocket) -> None:
        self._dashboards.add(ws)

    def unregister_dashboard(self, ws: WebSocket) -> None:
        self._dashboards.discard(ws)

    async def broadcast_to_dashboards(self, message: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in self._dashboards:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._dashboards.discard(ws)


hub = WSHub()
