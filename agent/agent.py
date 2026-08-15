import asyncio
import json
import logging
import os
import re
import socket
import subprocess

import httpx
import websockets

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("netmonitor.agent")

CONTROLLER_URL = os.environ["CONTROLLER_URL"].rstrip("/")  # e.g. http://controller:8000
AGENT_NAME = os.environ["AGENT_NAME"]
AGENT_VLAN_LABEL = os.environ.get("AGENT_VLAN_LABEL", "")
IPERF_PORT = int(os.environ.get("IPERF_PORT", "5201"))
HEARTBEAT_INTERVAL = int(os.environ.get("HEARTBEAT_INTERVAL_SECONDS", "10"))

WS_URL = CONTROLLER_URL.replace("http://", "ws://").replace("https://", "wss://")

PING_LOSS_RE = re.compile(r"(\d+(?:\.\d+)?)% packet loss")
PING_RTT_RE = re.compile(r"= [\d.]+/([\d.]+)/")


def detect_ip_address() -> str:
    """Priority: explicit override > WireGuard overlay address > OS route guess."""
    explicit = os.environ.get("AGENT_IP_ADDRESS")
    if explicit:
        return explicit

    wg_address = os.environ.get("WG_ADDRESS")
    if wg_address:
        return wg_address.split("/")[0]

    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))  # no packet actually sent, just resolves local route
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


AGENT_IP_ADDRESS = detect_ip_address()


class IperfServer:
    """Every agent runs iperf3 -s persistently so any agent can be picked as the
    server side of a test; role is chosen per-test from the dashboard, not fixed
    per agent."""

    def __init__(self, port: int):
        self.port = port
        self._stop = False
        self._proc: subprocess.Popen | None = None

    async def run_forever(self):
        while not self._stop:
            self._proc = subprocess.Popen(
                ["iperf3", "-s", "-p", str(self.port)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            logger.info("iperf3 server listening on port %s (pid %s)", self.port, self._proc.pid)
            await asyncio.get_event_loop().run_in_executor(None, self._proc.wait)
            if self._stop:
                return
            logger.warning("iperf3 server exited unexpectedly, restarting in 2s")
            await asyncio.sleep(2)

    def stop(self):
        self._stop = True
        if self._proc is not None:
            self._proc.terminate()


async def run_throughput_test(payload: dict) -> dict:
    test_id = payload["test_id"]
    target_ip = payload["target_ip"]
    target_port = payload["target_port"]
    protocol = payload.get("protocol", "tcp")
    streams = payload.get("streams", 1)
    duration = payload.get("duration_seconds", 10)

    cmd = ["iperf3", "-c", target_ip, "-p", str(target_port), "-t", str(duration), "-J"]
    if protocol == "udp":
        cmd.append("-u")
    if streams and streams > 1:
        cmd.extend(["-P", str(streams)])

    logger.info("throughput test %s -> running: %s", test_id, " ".join(cmd))
    proc = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    stdout, stderr = await proc.communicate()

    if proc.returncode != 0:
        return {
            "test_id": test_id,
            "status": "failed",
            "error_message": stderr.decode(errors="replace").strip() or f"iperf3 exited with code {proc.returncode}",
        }

    try:
        data = json.loads(stdout.decode())
    except json.JSONDecodeError as exc:
        return {"test_id": test_id, "status": "failed", "error_message": f"could not parse iperf3 output: {exc}"}

    if "error" in data:
        return {"test_id": test_id, "status": "failed", "error_message": data["error"]}

    intervals = [
        {
            "interval_start_s": interval["sum"]["start"],
            "bandwidth_mbps": interval["sum"]["bits_per_second"] / 1_000_000,
            "retransmits": interval["sum"].get("retransmits"),
        }
        for interval in data.get("intervals", [])
    ]

    end = data.get("end", {})
    summary = end.get("sum_received") or end.get("sum") or {}
    summary_mbps = summary.get("bits_per_second", 0) / 1_000_000

    return {
        "test_id": test_id,
        "status": "completed",
        "summary_mbps": summary_mbps,
        "raw_result": data,
        "intervals": intervals,
    }


async def ping_once(target_ip: str) -> tuple[float | None, float]:
    proc = await asyncio.create_subprocess_exec(
        "ping", "-c", "3", "-W", "1", target_ip,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, _ = await proc.communicate()
    text = stdout.decode(errors="replace")

    loss_match = PING_LOSS_RE.search(text)
    packet_loss_pct = float(loss_match.group(1)) if loss_match else 100.0

    rtt_match = PING_RTT_RE.search(text)
    rtt_ms = float(rtt_match.group(1)) if rtt_match else None

    return rtt_ms, packet_loss_pct


class PingMonitorRunner:
    def __init__(self):
        self._tasks: dict[str, asyncio.Task] = {}
        self.send_result = None  # set once the websocket connection is live

    def reconcile(self, monitors: list[dict]):
        wanted = {m["monitor_id"]: m for m in monitors}

        for monitor_id in list(self._tasks):
            if monitor_id not in wanted:
                self._tasks.pop(monitor_id).cancel()

        for monitor_id, cfg in wanted.items():
            if monitor_id not in self._tasks:
                self._tasks[monitor_id] = asyncio.create_task(self._loop(monitor_id, cfg))

    async def _loop(self, monitor_id: str, cfg: dict):
        peer_ip = cfg["peer_ip"]
        interval = cfg.get("interval_seconds", 5)
        while True:
            try:
                rtt_ms, packet_loss_pct = await ping_once(peer_ip)
                if self.send_result is not None:
                    await self.send_result(
                        {
                            "type": "ping_result",
                            "payload": {"monitor_id": monitor_id, "rtt_ms": rtt_ms, "packet_loss_pct": packet_loss_pct},
                        }
                    )
            except Exception:
                logger.exception("ping loop error for monitor %s", monitor_id)
            await asyncio.sleep(interval)

    def stop_all(self):
        for task in self._tasks.values():
            task.cancel()
        self._tasks.clear()


async def register() -> str:
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{CONTROLLER_URL}/api/agents/register",
            json={
                "name": AGENT_NAME,
                "vlan_label": AGENT_VLAN_LABEL,
                "ip_address": AGENT_IP_ADDRESS,
                "iperf_port": IPERF_PORT,
                "capabilities": ["throughput", "ping"],
            },
            timeout=10,
        )
        resp.raise_for_status()
        return resp.json()["id"]


async def heartbeat_loop(ws):
    while True:
        await asyncio.sleep(HEARTBEAT_INTERVAL)
        await ws.send(json.dumps({"type": "heartbeat", "payload": {}}))


async def handle_throughput_test(ws, payload: dict):
    result = await run_throughput_test(payload)
    await ws.send(json.dumps({"type": "throughput_result", "payload": result}))


async def connection_loop(ping_runner: PingMonitorRunner):
    backoff = 2
    while True:
        try:
            agent_id = await register()
            logger.info("registered as agent_id=%s ip=%s vlan=%s", agent_id, AGENT_IP_ADDRESS, AGENT_VLAN_LABEL)

            async with websockets.connect(f"{WS_URL}/ws/agent/{agent_id}") as ws:
                logger.info("connected to controller")
                backoff = 2

                async def send_result(message: dict):
                    await ws.send(json.dumps(message))

                ping_runner.send_result = send_result
                hb_task = asyncio.create_task(heartbeat_loop(ws))
                try:
                    async for raw in ws:
                        message = json.loads(raw)
                        msg_type = message.get("type")
                        payload = message.get("payload", {})

                        if msg_type == "run_throughput_test":
                            asyncio.create_task(handle_throughput_test(ws, payload))
                        elif msg_type == "configure_monitors":
                            ping_runner.reconcile(payload.get("monitors", []))
                        else:
                            logger.warning("unknown message type from controller: %s", msg_type)
                finally:
                    hb_task.cancel()
                    ping_runner.stop_all()
                    ping_runner.send_result = None
        except Exception:
            logger.exception("connection to controller lost, retrying in %ss", backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 30)


async def main():
    iperf_server = IperfServer(IPERF_PORT)
    server_task = asyncio.create_task(iperf_server.run_forever())
    ping_runner = PingMonitorRunner()
    try:
        await connection_loop(ping_runner)
    finally:
        iperf_server.stop()
        server_task.cancel()


if __name__ == "__main__":
    asyncio.run(main())
