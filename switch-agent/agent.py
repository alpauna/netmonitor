import asyncio
import json
import logging
import os
import re

import httpx
import websockets

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("netmonitor.switch-agent")

CONTROLLER_URL = os.environ["CONTROLLER_URL"].rstrip("/")
AGENT_NAME = os.environ["AGENT_NAME"]
AGENT_CAPABILITY = os.environ.get("AGENT_CAPABILITY", "tplink_cli")
HEARTBEAT_INTERVAL = int(os.environ.get("HEARTBEAT_INTERVAL_SECONDS", "10"))

WS_URL = CONTROLLER_URL.replace("http://", "ws://").replace("https://", "wss://")

# This agent doesn't test throughput between itself and anything, so it has
# no meaningful "own" address to advertise -- it's a relay that reaches out
# to whatever target_ip a query_device command gives it.
AGENT_IP_ADDRESS = os.environ.get("AGENT_IP_ADDRESS", "0.0.0.0")

_LEGACY_SSH_OPTS = [
    "-tt",
    "-o", "StrictHostKeyChecking=accept-new",
    "-o", "UserKnownHostsFile=/dev/null",
    "-o", "KexAlgorithms=+diffie-hellman-group1-sha1",
    "-o", "HostKeyAlgorithms=+ssh-dss,ssh-rsa",
    "-o", "Ciphers=+aes128-cbc,3des-cbc",
    "-o", "MACs=+hmac-sha1,hmac-md5",
]

_OPERATION_COMMANDS = {
    "get_system_info": "show system-info",
    "get_vlans": "show vlan",
    "get_interfaces": "show interface status",
}


def _tcl_literal(value: str) -> str:
    """Wrap a value in Tcl brace-quoting so expect/Tcl treats it as a literal
    with no substitution -- safe for passwords containing most special
    characters. Values containing literal braces aren't supported (none of
    the credentials this agent handles do)."""
    return "{" + value.replace("{", "").replace("}", "") + "}"


def _build_expect_script(target_ip: str, user: str, password: str, command: str) -> str:
    ssh_cmd = "ssh " + " ".join(_LEGACY_SSH_OPTS) + f" {user}@{target_ip}"
    pw = _tcl_literal(password)
    return f"""
log_user 1
set timeout 15
set pw {pw}
spawn {ssh_cmd}
expect {{
  -re "(?i)password:" {{ send "$pw\\r"; exp_continue }}
  -re {{[>#]\\s*$}} {{ }}
  timeout {{ puts "NETMONITOR_NO_PROMPT"; exit 1 }}
}}
send "enable\\r"
expect {{
  -re "(?i)password:" {{ send "$pw\\r"; exp_continue }}
  -re {{#\\s*$}} {{ }}
  timeout {{ puts "NETMONITOR_NO_ENABLE"; exit 1 }}
}}
send "{command}\\r"
expect {{
  -re "Press any key to continue" {{ send " "; exp_continue }}
  -re {{#\\s*$}} {{ }}
  timeout {{ }}
}}
send "exit\\r"
expect eof
"""


async def _run_ssh_command(target_ip: str, user: str, password: str, command: str) -> str:
    script = _build_expect_script(target_ip, user, password, command)
    proc = await asyncio.create_subprocess_exec(
        "expect", "-f", "-",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await asyncio.wait_for(proc.communicate(script.encode()), timeout=30)
    text = stdout.decode(errors="replace")
    if "NETMONITOR_NO_PROMPT" in text:
        raise RuntimeError("never reached a shell prompt (bad credentials or unsupported auth)")
    if "NETMONITOR_NO_ENABLE" in text:
        raise RuntimeError("never reached privileged (enable) mode")
    return text


def _parse_system_info(raw: str) -> dict:
    """Best-effort key: value parser -- not verified against real
    `show system-info` output (only `show vlan` was captured live this
    session), so falls back to returning the raw text if nothing
    recognizable is found rather than fabricating structure."""
    info = {}
    for line in raw.splitlines():
        m = re.match(r"\s*([\w .-]+?)\s*:\s*(.+?)\s*$", line)
        if not m:
            continue
        key, value = m.group(1).lower(), m.group(2)
        if "description" in key or "model" in key:
            info["model"] = value
        elif "device name" in key or "hostname" in key or "system name" in key:
            info["hostname"] = value
    if not info:
        return {"model": None, "hostname": None, "raw": raw}
    info.setdefault("model", None)
    info.setdefault("hostname", None)
    return info


def _parse_vlans(raw: str) -> list:
    """Parser built against the real `show vlan` output captured live
    against main-switch this session: a fixed-width table (VLAN / Name /
    Status / Ports), where the Ports column wraps onto continuation lines
    with the other columns blank."""
    lines = raw.splitlines()
    header_idx = next((i for i, l in enumerate(lines) if re.match(r"-----\s+-+\s+-+\s+-+", l)), None)
    if header_idx is None:
        return []

    header_line = lines[header_idx]
    col_starts = [m.start() for m in re.finditer(r"-+", header_line)]
    name_start, status_start, ports_start = col_starts[1], col_starts[2], col_starts[3]

    vlans = []
    current = None
    for line in lines[header_idx + 1:]:
        if not line.strip():
            if current:
                vlans.append(current)
                current = None
            continue
        vlan_field = line[:name_start].strip()
        if vlan_field.isdigit():
            if current:
                vlans.append(current)
            current = {
                "vlan_id": int(vlan_field),
                "label": line[name_start:status_start].strip(),
                "ports": [],
            }
            port_text = line[ports_start:].strip()
        elif current is not None and line[:ports_start].strip() == "":
            port_text = line[ports_start:].strip()
        else:
            # Hit a different table (e.g. MVR) or the trailing prompt -- done.
            break
        if current is not None and port_text:
            current["ports"].extend(p.strip() for p in port_text.split(",") if p.strip())
    if current:
        vlans.append(current)
    return vlans


def _parse_interfaces(raw: str) -> list:
    """Best-effort: pulls port-like tokens (Gi1/0/x, Te1/0/x, Po x) and
    whatever up/down-ish word appears on the same line. Not verified
    against real `show interface status` output -- only `show vlan` was
    captured live this session."""
    interfaces = []
    for line in raw.splitlines():
        m = re.match(r"\s*((?:Gi|Te|Fa|Po)\S+)\s+(.*)$", line)
        if not m:
            continue
        name, rest = m.group(1), m.group(2)
        status = "up" if re.search(r"\bup\b", rest, re.IGNORECASE) else (
            "down" if re.search(r"\bdown\b", rest, re.IGNORECASE) else "unknown"
        )
        interfaces.append({"name": name, "status": status, "description": rest.strip() or None})
    return interfaces


_PARSERS = {
    "get_system_info": _parse_system_info,
    "get_vlans": _parse_vlans,
    "get_interfaces": _parse_interfaces,
}


async def handle_query_device(payload: dict) -> dict:
    device_id = payload["device_id"]
    operation = payload["operation"]
    target_ip = payload.get("target_ip")
    credentials = payload.get("credentials") or {}

    response = {"device_id": device_id, "operation": operation}

    command = _OPERATION_COMMANDS.get(operation)
    if command is None:
        return {**response, "status": "error", "error_message": f"unsupported operation: {operation}"}
    if not target_ip:
        return {**response, "status": "error", "error_message": "device has no management_ip set"}

    user = credentials.get("ssh_user", "admin")
    password = credentials.get("ssh_password", "")

    try:
        raw = await _run_ssh_command(target_ip, user, password, command)
        result = _PARSERS[operation](raw)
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
