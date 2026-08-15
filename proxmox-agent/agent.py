import asyncio
import json
import logging
import os

import httpx
import websockets

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("netmonitor.proxmox-agent")

CONTROLLER_URL = os.environ["CONTROLLER_URL"].rstrip("/")
AGENT_NAME = os.environ["AGENT_NAME"]
AGENT_CAPABILITY = os.environ.get("AGENT_CAPABILITY", "proxmox_api")
HEARTBEAT_INTERVAL = int(os.environ.get("HEARTBEAT_INTERVAL_SECONDS", "10"))
AGENT_IP_ADDRESS = os.environ.get("AGENT_IP_ADDRESS", "0.0.0.0")

WS_URL = CONTROLLER_URL.replace("http://", "ws://").replace("https://", "wss://")


async def _pve_get(target_ip: str, token_id: str, token_secret: str, path: str) -> dict:
    url = f"https://{target_ip}:8006/api2/json{path}"
    headers = {"Authorization": f"PVEAPIToken={token_id}={token_secret}"}
    # Proxmox's default cert is self-signed in a homelab setup; this agent
    # only ever talks to management_ip addresses the user configured on a
    # trusted LAN, same trust model as the rest of this project.
    async with httpx.AsyncClient(verify=False, timeout=10) as client:
        resp = await client.get(url, headers=headers)
        resp.raise_for_status()
        return resp.json()["data"]


async def _get_system_info(target_ip: str, token_id: str, token_secret: str) -> dict:
    data = await _pve_get(target_ip, token_id, token_secret, "/version")
    return {"model": f"Proxmox VE {data.get('version')}", "hostname": None}


async def _get_cluster_status(target_ip: str, token_id: str, token_secret: str) -> list:
    data = await _pve_get(target_ip, token_id, token_secret, "/cluster/status")
    return [
        {
            "name": entry.get("name"),
            "type": entry.get("type"),
            "online": bool(entry.get("online", entry.get("quorate"))),
            "ip": entry.get("ip"),
        }
        for entry in data
    ]


async def _list_vms(target_ip: str, token_id: str, token_secret: str) -> list:
    data = await _pve_get(target_ip, token_id, token_secret, "/cluster/resources?type=vm")
    return [
        {
            "vmid": entry.get("vmid"),
            "name": entry.get("name"),
            "node": entry.get("node"),
            "status": entry.get("status"),
            "type": entry.get("type"),
        }
        for entry in data
    ]


_OPERATIONS = {
    "get_system_info": _get_system_info,
    "get_cluster_status": _get_cluster_status,
    "list_vms": _list_vms,
}


async def handle_query_device(payload: dict) -> dict:
    device_id = payload["device_id"]
    operation = payload["operation"]
    target_ip = payload.get("target_ip")
    credentials = payload.get("credentials") or {}

    response = {"device_id": device_id, "operation": operation}

    handler = _OPERATIONS.get(operation)
    if handler is None:
        return {**response, "status": "error", "error_message": f"unsupported operation: {operation}"}
    if not target_ip:
        return {**response, "status": "error", "error_message": "device has no management_ip set"}

    token_id = credentials.get("token_id")
    token_secret = credentials.get("token_secret")
    if not token_id or not token_secret:
        return {**response, "status": "error", "error_message": "credentials missing token_id/token_secret"}

    try:
        result = await handler(target_ip, token_id, token_secret)
        return {**response, "status": "ok", "result": result}
    except Exception as e:
        logger.exception("query_device failed for %s op=%s", target_ip, operation)
        return {**response, "status": "error", "error_message": str(e)}


async def register() -> str:
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{CONTROLLER_URL}/api/agents/register",
            json={
                "name": AGENT_NAME,
                "vlan_label": "",
                "ip_address": AGENT_IP_ADDRESS,
                "iperf_port": 0,
                "capabilities": [AGENT_CAPABILITY],
            },
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json()["id"]


async def heartbeat_loop(ws):
    while True:
        await asyncio.sleep(HEARTBEAT_INTERVAL)
        await ws.send(json.dumps({"type": "heartbeat", "payload": {}}))


async def connection_loop():
    backoff = 2
    while True:
        try:
            agent_id = await register()
            logger.info("registered as agent_id=%s capability=%s", agent_id, AGENT_CAPABILITY)

            async with websockets.connect(f"{WS_URL}/ws/agent/{agent_id}") as ws:
                logger.info("connected to controller")
                backoff = 2
                hb_task = asyncio.create_task(heartbeat_loop(ws))
                try:
                    async for raw in ws:
                        message = json.loads(raw)
                        msg_type = message.get("type")
                        payload = message.get("payload", {})

                        if msg_type == "query_device":
                            asyncio.create_task(_handle_and_reply(ws, payload))
                        elif msg_type == "configure_monitors":
                            pass  # this agent type doesn't do ping monitoring
                        else:
                            logger.warning("unknown message type from controller: %s", msg_type)
                finally:
                    hb_task.cancel()
        except Exception:
            logger.exception("connection to controller lost, retrying in %ss", backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30)


async def _handle_and_reply(ws, payload: dict):
    result = await handle_query_device(payload)
    await ws.send(json.dumps({"type": "device_query_result", "payload": result}))


if __name__ == "__main__":
    asyncio.run(connection_loop())
