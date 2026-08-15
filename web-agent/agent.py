import asyncio
import hashlib
import json
import logging
import os
import re

import httpx
import websockets

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("netmonitor.web-agent")

CONTROLLER_URL = os.environ["CONTROLLER_URL"].rstrip("/")
AGENT_NAME = os.environ["AGENT_NAME"]
AGENT_CAPABILITY = os.environ.get("AGENT_CAPABILITY", "web_scrape")
HEARTBEAT_INTERVAL = int(os.environ.get("HEARTBEAT_INTERVAL_SECONDS", "10"))
AGENT_IP_ADDRESS = os.environ.get("AGENT_IP_ADDRESS", "0.0.0.0")

WS_URL = CONTROLLER_URL.replace("http://", "ws://").replace("https://", "wss://")


def _linksys_md5_password_transform(password: str) -> str:
    """Replicates the client-side password scrambling in this router's
    login.asp en_value() JS function (not real security, just obscurity --
    a fixed transform with no server-provided nonce). Ported from
    dnsmasq-ui's already-validated implementation
    (_linksys_md5_password_transform in app-multi-zone.py), re-verified
    live this session against a real Linksys E5400 at 192.168.7.21:
    buffer = password + zero-padded length, then a 64-char cycle through
    that buffer, MD5'd."""
    buffer1 = password
    length2 = len(password)
    buffer1 += f"0{length2}" if length2 < 10 else str(length2)
    length2 += 2
    pseed2 = "".join(buffer1[p % length2] for p in range(64))
    return hashlib.md5(pseed2.encode()).hexdigest()


_PASSWORD_TRANSFORMS = {
    "none": lambda pw: pw,
    "linksys_md5": _linksys_md5_password_transform,
}

# Registry of known device web-UI login flows, keyed by the name a Device's
# credentials.login_profile sets. Add to this only once a new device has
# actually been probed and validated -- don't guess a vendor's login scheme
# blind (same rule dnsmasq-ui's own registry follows).
_VENDOR_PROFILES = {
    "linksys_e5400": {
        "login_path": "/login.cgi",
        "login_fields": {
            "submit_button": "login",
            "change_action": "",
            "action": "Apply",
            "wait_time": "19",
            "submit_type": "",
        },
        "username_field": "http_username",
        "password_field": "http_passwd",
        "password_transform": "linksys_md5",
        "default_username": "admin",
        "session_regex": r"session_id=([a-f0-9]+)",
        "detect_path": "/index.asp?session_id={session_id}",
        "system_info_regexes": {
            "firmware": r"Capture\(share\.firmwarever\)</script>:\s*([\d.]+)",
            "model": r'class="linksys-ModelName">([^<]+)</span>',
        },
    },
}


async def _get_system_info(target_ip: str, user: str, password: str, profile_name: str) -> dict:
    profile = _VENDOR_PROFILES.get(profile_name)
    if profile is None:
        raise RuntimeError(f"unknown login_profile: {profile_name}")

    transform = _PASSWORD_TRANSFORMS[profile["password_transform"]]
    fields = dict(profile["login_fields"])
    fields[profile["username_field"]] = user or profile.get("default_username", "")
    fields[profile["password_field"]] = transform(password)

    base = f"http://{target_ip}"
    async with httpx.AsyncClient(timeout=10) as client:
        login_resp = await client.post(f"{base}{profile['login_path']}", data=fields)
        login_resp.raise_for_status()

        match = re.search(profile["session_regex"], login_resp.text)
        if not match:
            raise RuntimeError("login did not return a recognizable session -- check credentials")
        session_id = match.group(1)

        detect_url = base + profile["detect_path"].format(session_id=session_id)
        page_resp = await client.get(detect_url)
        page_resp.raise_for_status()

        result = {}
        for key, pattern in profile["system_info_regexes"].items():
            m = re.search(pattern, page_resp.text)
            result[key] = m.group(1).strip() if m else None
        return result


_OPERATIONS = {
    "get_system_info": _get_system_info,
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

    profile_name = credentials.get("login_profile")
    if not profile_name:
        return {**response, "status": "error", "error_message": "credentials missing login_profile"}

    try:
        result = await handler(target_ip, credentials.get("web_user", ""), credentials.get("web_password", ""), profile_name)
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
