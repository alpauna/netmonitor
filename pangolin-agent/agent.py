import asyncio
import json
import logging
import os
import tempfile

import httpx
import websockets

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("netmonitor.pangolin-agent")

CONTROLLER_URL = os.environ["CONTROLLER_URL"].rstrip("/")
AGENT_NAME = os.environ["AGENT_NAME"]
AGENT_CAPABILITY = os.environ.get("AGENT_CAPABILITY", "pangolin_status")
HEARTBEAT_INTERVAL = int(os.environ.get("HEARTBEAT_INTERVAL_SECONDS", "10"))
AGENT_IP_ADDRESS = os.environ.get("AGENT_IP_ADDRESS", "0.0.0.0")

WS_URL = CONTROLLER_URL.replace("http://", "ws://").replace("https://", "wss://")

_SSH_OPTS = ["-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=accept-new", "-o", "ConnectTimeout=8"]

# Reached over SSH rather than Pangolin's own REST API -- the integration API
# needs a root API key generated through its admin UI (no way to fetch that
# non-interactively), and this VM's SSH access was already proven reliable
# this session, so it's the simpler and more honest transport for now.
_STACK_CONTAINERS = ["pangolin", "gerbil", "traefik"]


async def _run_ssh(target_ip: str, user: str, private_key: str, command: str) -> str:
    with tempfile.NamedTemporaryFile("w", suffix=".key", delete=False) as f:
        f.write(private_key if private_key.endswith("\n") else private_key + "\n")
        key_path = f.name
    os.chmod(key_path, 0o600)
    try:
        proc = await asyncio.create_subprocess_exec(
            "ssh", *_SSH_OPTS, "-i", key_path, f"{user}@{target_ip}", command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=15)
        if proc.returncode != 0:
            raise RuntimeError(stderr.decode(errors="replace").strip() or f"ssh exited {proc.returncode}")
        return stdout.decode(errors="replace")
    finally:
        os.unlink(key_path)


async def _get_system_info(target_ip: str, user: str, private_key: str) -> dict:
    out = await _run_ssh(target_ip, user, private_key, "hostname && uptime")
    lines = out.strip().splitlines()
    return {"model": None, "hostname": lines[0] if lines else None, "uptime": lines[1] if len(lines) > 1 else None}


async def _get_service_status(target_ip: str, user: str, private_key: str) -> dict:
    out = await _run_ssh(
        target_ip,
        user,
        private_key,
        "sudo -n docker ps --format '{{.Names}}\\t{{.Status}}'",
    )
    statuses = {}
    for line in out.strip().splitlines():
        parts = line.split("\t", 1)
        if len(parts) == 2:
            statuses[parts[0]] = parts[1]
    return {name: statuses.get(name, "not running") for name in _STACK_CONTAINERS}


async def _get_sites(target_ip: str, user: str, private_key: str, api_key: str, org_id: str) -> list:
    """Calls Pangolin's own integration API rather than SSHing for this one --
    it runs on a separate internal port (3003 by default, server.integration_port
    in config.yml) not reachable from outside the VM, so we reach it via
    `docker exec` over the same SSH connection used for the other operations.
    Route is /v1/org/{orgId}/sites, NOT /api/v1/org/... (that path requires a
    browser session, not an API key -- see verifyApiKey vs
    verifySessionUserMiddleware in Pangolin's own source)."""
    if not api_key:
        raise RuntimeError("credentials missing pangolin_api_key")
    out = await _run_ssh(
        target_ip,
        user,
        private_key,
        f"sudo -n docker exec pangolin curl -sS -m 8 http://localhost:3003/v1/org/{org_id}/sites "
        f"-H 'Authorization: Bearer {api_key}'",
    )
    data = json.loads(out)
    if not data.get("success"):
        raise RuntimeError(data.get("message", "Pangolin API request failed"))
    return [
        {
            "name": site.get("name"),
            "online": site.get("online"),
            "type": site.get("type"),
            "subnet": site.get("subnet"),
            "resourceCount": site.get("resourceCount"),
        }
        for site in data["data"]["sites"]
    ]


_OPERATIONS = {
    "get_system_info": _get_system_info,
    "get_service_status": _get_service_status,
    "get_sites": _get_sites,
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

    user = credentials.get("ssh_user", "debian")
    private_key = credentials.get("ssh_private_key")
    if not private_key:
        return {**response, "status": "error", "error_message": "credentials missing ssh_private_key"}

    try:
        if operation == "get_sites":
            result = await handler(
                target_ip, user, private_key, credentials.get("pangolin_api_key"), credentials.get("org_id", "home")
            )
        else:
            result = await handler(target_ip, user, private_key)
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
                            pass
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
