"""Thin wrapper around `wg`/`ip` for live peer reconciliation on the
controller's wg0 interface. Bringing the interface up (including the
kernel-module/wireguard-go fallback) happens once in the container
entrypoint (see controller/wg-up.sh) before the app starts; this module only
adds/removes peers on the already-running interface.
"""

import asyncio
import logging

logger = logging.getLogger("netmonitor.wireguard")

WG_INTERFACE = "wg0"


async def _run(*args: str) -> None:
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        logger.warning("command failed: %s -> %s", " ".join(args), stderr.decode().strip())


async def generate_keypair() -> tuple[str, str]:
    proc = await asyncio.create_subprocess_shell(
        "wg genkey",
        stdout=asyncio.subprocess.PIPE,
    )
    stdout, _ = await proc.communicate()
    private_key = stdout.decode().strip()

    proc = await asyncio.create_subprocess_shell(
        "wg pubkey",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
    )
    stdout, _ = await proc.communicate(input=(private_key + "\n").encode())
    public_key = stdout.decode().strip()
    return private_key, public_key


async def add_peer(public_key: str, overlay_ip: str) -> None:
    await _run("wg", "set", WG_INTERFACE, "peer", public_key, "allowed-ips", f"{overlay_ip}/32")


async def remove_peer(public_key: str) -> None:
    await _run("wg", "set", WG_INTERFACE, "peer", public_key, "remove")


async def reconcile_peers() -> None:
    """wg0 is recreated fresh on every container start, so any peers already
    registered in the database need to be re-added to the live interface."""
    from sqlalchemy import select

    from app.db import async_session
    from app.models import VpnPeer

    async with async_session() as session:
        result = await session.execute(select(VpnPeer))
        peers = result.scalars().all()
        for peer in peers:
            await add_peer(peer.public_key, peer.overlay_ip)
        if peers:
            logger.info("re-added %d WireGuard peer(s) to wg0 after restart", len(peers))
