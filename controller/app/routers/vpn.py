import ipaddress
import pathlib
import uuid

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app import wireguard
from app.config import settings
from app.db import async_session
from app.models import VpnPeer
from app.schemas import VpnPeerConfigOut, VpnPeerCreate, VpnPeerOut

router = APIRouter(prefix="/api/vpn/peers", tags=["vpn"])


def _server_public_key() -> str:
    path = pathlib.Path(settings.wg_key_dir) / "server.pub"
    return path.read_text().strip()


async def _allocate_overlay_ip(existing: set[str]) -> str:
    network = ipaddress.ip_network(settings.wg_subnet_cidr, strict=False)
    hosts = list(network.hosts())
    server_ip = str(hosts[0])  # reserved for the controller itself
    for host in hosts[1:]:
        ip = str(host)
        if ip != server_ip and ip not in existing:
            return ip
    raise HTTPException(status_code=409, detail="WireGuard overlay subnet is exhausted")


@router.post("", response_model=VpnPeerOut)
async def create_peer(body: VpnPeerCreate):
    async with async_session() as session:
        existing_name = await session.execute(select(VpnPeer).where(VpnPeer.name == body.name))
        if existing_name.scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail="a peer with this name already exists")

        existing_ips_result = await session.execute(select(VpnPeer.overlay_ip))
        existing_ips = {row[0] for row in existing_ips_result.all()}
        overlay_ip = await _allocate_overlay_ip(existing_ips)

        private_key, public_key = await wireguard.generate_keypair()

        peer = VpnPeer(name=body.name, public_key=public_key, private_key=private_key, overlay_ip=overlay_ip)
        session.add(peer)
        await session.commit()
        await session.refresh(peer)

        await wireguard.add_peer(public_key, overlay_ip)
        return peer


@router.get("", response_model=list[VpnPeerOut])
async def list_peers():
    async with async_session() as session:
        result = await session.execute(select(VpnPeer).order_by(VpnPeer.created_at))
        return result.scalars().all()


@router.get("/{peer_id}/config", response_model=VpnPeerConfigOut)
async def get_peer_config(peer_id: uuid.UUID):
    async with async_session() as session:
        peer = await session.get(VpnPeer, peer_id)
        if peer is None:
            raise HTTPException(status_code=404, detail="peer not found")

        network = ipaddress.ip_network(settings.wg_subnet_cidr, strict=False)
        return VpnPeerConfigOut(
            name=peer.name,
            overlay_ip=peer.overlay_ip,
            wg_private_key=peer.private_key,
            wg_address=f"{peer.overlay_ip}/{network.prefixlen}",
            wg_server_public_key=_server_public_key(),
            wg_server_endpoint=settings.wg_server_endpoint,
            wg_allowed_ips=settings.wg_subnet_cidr,
        )


@router.delete("/{peer_id}", status_code=204)
async def revoke_peer(peer_id: uuid.UUID):
    async with async_session() as session:
        peer = await session.get(VpnPeer, peer_id)
        if peer is None:
            raise HTTPException(status_code=404, detail="peer not found")
        await wireguard.remove_peer(peer.public_key)
        await session.delete(peer)
        await session.commit()
