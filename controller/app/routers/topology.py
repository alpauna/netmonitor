import asyncio
import uuid

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app import device_query
from app.db import async_session
from app.models import Device, DeviceQueryResult, Interface, InterfaceVlan, Link, Vlan
from app.schemas import (
    DeviceCreate,
    DeviceCredentialsUpdate,
    DeviceOut,
    DeviceQueryCreate,
    DeviceQueryResultOut,
    DeviceUpdate,
    InterfaceCreate,
    InterfaceOut,
    InterfaceUpdate,
    InterfaceVlanCreate,
    InterfaceVlanOut,
    LinkCreate,
    LinkEndpointOut,
    LinkOut,
    VlanCreate,
    VlanOut,
    VlanUpdate,
)

router = APIRouter(prefix="/api/topology", tags=["topology"])

# asyncio only holds a weak reference to a task -- without keeping our own
# strong reference here, a fire-and-forget task can be garbage-collected
# mid-run. See https://docs.python.org/3/library/asyncio-task.html#asyncio.create_task
_background_tasks: set[asyncio.Task] = set()


def _run_in_background(coro) -> None:
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


_INTERFACE_LOAD_OPTS = (
    selectinload(Interface.vlan_links).selectinload(InterfaceVlan.vlan),
    selectinload(Interface.agents),
)


def _link_endpoint(iface: Interface) -> LinkEndpointOut:
    return LinkEndpointOut(
        id=iface.id, name=iface.name, alias=iface.alias, device_id=iface.device_id, device_name=iface.device.name
    )


def _link_out(link: Link) -> LinkOut:
    return LinkOut(
        id=link.id,
        interface_a=_link_endpoint(link.interface_a),
        interface_b=_link_endpoint(link.interface_b),
        notes=link.notes,
        created_at=link.created_at,
    )


# -- devices --


@router.post("/devices", response_model=DeviceOut)
async def create_device(body: DeviceCreate):
    async with async_session() as session:
        existing = await session.execute(select(Device).where(Device.name == body.name))
        if existing.scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail="a device with this name already exists")
        device = Device(**body.model_dump())
        session.add(device)
        await session.commit()
        await session.refresh(device)
        return device


@router.get("/devices", response_model=list[DeviceOut])
async def list_devices():
    async with async_session() as session:
        result = await session.execute(select(Device).order_by(Device.name))
        return result.scalars().all()


@router.patch("/devices/{device_id}", response_model=DeviceOut)
async def update_device(device_id: uuid.UUID, body: DeviceUpdate):
    async with async_session() as session:
        device = await session.get(Device, device_id)
        if device is None:
            raise HTTPException(status_code=404, detail="device not found")
        for field, value in body.model_dump(exclude_unset=True).items():
            setattr(device, field, value)
        await session.commit()
        await session.refresh(device)
        return device


@router.delete("/devices/{device_id}", status_code=204)
async def delete_device(device_id: uuid.UUID):
    async with async_session() as session:
        device = await session.get(Device, device_id)
        if device is None:
            raise HTTPException(status_code=404, detail="device not found")
        await session.delete(device)
        await session.commit()


@router.put("/devices/{device_id}/credentials", status_code=204)
async def set_device_credentials(device_id: uuid.UUID, body: DeviceCredentialsUpdate):
    async with async_session() as session:
        device = await session.get(Device, device_id)
        if device is None:
            raise HTTPException(status_code=404, detail="device not found")
        device.credentials = body.credentials
        await session.commit()


@router.post("/devices/{device_id}/query", status_code=202)
async def query_device(device_id: uuid.UUID, body: DeviceQueryCreate):
    async with async_session() as session:
        device = await session.get(Device, device_id)
        if device is None:
            raise HTTPException(status_code=404, detail="device not found")
    _run_in_background(device_query.run_query(device_id, body.operation))


@router.get("/devices/{device_id}/query-results", response_model=list[DeviceQueryResultOut])
async def list_device_query_results(device_id: uuid.UUID, operation: str | None = None, limit: int = 50):
    async with async_session() as session:
        query = select(DeviceQueryResult).where(DeviceQueryResult.device_id == device_id)
        if operation is not None:
            query = query.where(DeviceQueryResult.operation == operation)
        query = query.order_by(DeviceQueryResult.recorded_at.desc()).limit(limit)
        result = await session.execute(query)
        return result.scalars().all()


# -- interfaces --


@router.post("/interfaces", response_model=InterfaceOut)
async def create_interface(body: InterfaceCreate):
    async with async_session() as session:
        device = await session.get(Device, body.device_id)
        if device is None:
            raise HTTPException(status_code=404, detail="device not found")
        if body.parent_interface_id is not None:
            parent = await session.get(Interface, body.parent_interface_id)
            if parent is None:
                raise HTTPException(status_code=404, detail="parent interface not found")

        iface = Interface(**body.model_dump())
        session.add(iface)
        await session.commit()

        result = await session.execute(
            select(Interface).options(*_INTERFACE_LOAD_OPTS).where(Interface.id == iface.id)
        )
        return result.scalar_one()


@router.get("/interfaces", response_model=list[InterfaceOut])
async def list_interfaces(device_id: uuid.UUID | None = None):
    async with async_session() as session:
        query = select(Interface).options(*_INTERFACE_LOAD_OPTS)
        if device_id is not None:
            query = query.where(Interface.device_id == device_id)
        result = await session.execute(query.order_by(Interface.name))
        return result.scalars().all()


@router.patch("/interfaces/{interface_id}", response_model=InterfaceOut)
async def update_interface(interface_id: uuid.UUID, body: InterfaceUpdate):
    async with async_session() as session:
        iface = await session.get(Interface, interface_id)
        if iface is None:
            raise HTTPException(status_code=404, detail="interface not found")
        for field, value in body.model_dump(exclude_unset=True).items():
            setattr(iface, field, value)
        await session.commit()

        result = await session.execute(
            select(Interface).options(*_INTERFACE_LOAD_OPTS).where(Interface.id == interface_id)
        )
        return result.scalar_one()


@router.delete("/interfaces/{interface_id}", status_code=204)
async def delete_interface(interface_id: uuid.UUID):
    async with async_session() as session:
        iface = await session.get(Interface, interface_id)
        if iface is None:
            raise HTTPException(status_code=404, detail="interface not found")
        await session.delete(iface)
        await session.commit()


@router.post("/interfaces/{interface_id}/vlans", response_model=InterfaceVlanOut)
async def attach_vlan(interface_id: uuid.UUID, body: InterfaceVlanCreate):
    async with async_session() as session:
        iface = await session.get(Interface, interface_id)
        if iface is None:
            raise HTTPException(status_code=404, detail="interface not found")
        vlan = await session.get(Vlan, body.vlan_id)
        if vlan is None:
            raise HTTPException(status_code=404, detail="vlan not found")

        existing = await session.execute(
            select(InterfaceVlan).where(
                InterfaceVlan.interface_id == interface_id, InterfaceVlan.vlan_id == body.vlan_id
            )
        )
        if existing.scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail="this vlan is already attached to this interface")

        link = InterfaceVlan(interface_id=interface_id, vlan_id=body.vlan_id, mode=body.mode)
        session.add(link)
        await session.commit()

        result = await session.execute(
            select(InterfaceVlan).options(selectinload(InterfaceVlan.vlan)).where(InterfaceVlan.id == link.id)
        )
        return result.scalar_one()


@router.delete("/interfaces/{interface_id}/vlans/{vlan_id}", status_code=204)
async def detach_vlan(interface_id: uuid.UUID, vlan_id: uuid.UUID):
    async with async_session() as session:
        result = await session.execute(
            select(InterfaceVlan).where(InterfaceVlan.interface_id == interface_id, InterfaceVlan.vlan_id == vlan_id)
        )
        link = result.scalar_one_or_none()
        if link is None:
            raise HTTPException(status_code=404, detail="vlan is not attached to this interface")
        await session.delete(link)
        await session.commit()


# -- vlans --


@router.post("/vlans", response_model=VlanOut)
async def create_vlan(body: VlanCreate):
    async with async_session() as session:
        existing = await session.execute(select(Vlan).where(Vlan.vlan_id == body.vlan_id))
        if existing.scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail="a vlan with this id already exists")
        vlan = Vlan(**body.model_dump())
        session.add(vlan)
        await session.commit()
        await session.refresh(vlan)
        return vlan


@router.get("/vlans", response_model=list[VlanOut])
async def list_vlans():
    async with async_session() as session:
        result = await session.execute(select(Vlan).order_by(Vlan.vlan_id))
        return result.scalars().all()


@router.patch("/vlans/{vlan_id}", response_model=VlanOut)
async def update_vlan(vlan_id: uuid.UUID, body: VlanUpdate):
    async with async_session() as session:
        vlan = await session.get(Vlan, vlan_id)
        if vlan is None:
            raise HTTPException(status_code=404, detail="vlan not found")
        for field, value in body.model_dump(exclude_unset=True).items():
            setattr(vlan, field, value)
        await session.commit()
        await session.refresh(vlan)
        return vlan


@router.delete("/vlans/{vlan_id}", status_code=204)
async def delete_vlan(vlan_id: uuid.UUID):
    async with async_session() as session:
        vlan = await session.get(Vlan, vlan_id)
        if vlan is None:
            raise HTTPException(status_code=404, detail="vlan not found")
        await session.delete(vlan)
        await session.commit()


# -- links --


@router.post("/links", response_model=LinkOut)
async def create_link(body: LinkCreate):
    if body.interface_a_id == body.interface_b_id:
        raise HTTPException(status_code=400, detail="a link needs two different interfaces")

    async with async_session() as session:
        result = await session.execute(
            select(Interface).where(Interface.id.in_([body.interface_a_id, body.interface_b_id]))
        )
        if len(result.scalars().all()) != 2:
            raise HTTPException(status_code=404, detail="interface not found")

        existing = await session.execute(
            select(Link).where(
                Link.interface_a_id.in_([body.interface_a_id, body.interface_b_id]),
                Link.interface_b_id.in_([body.interface_a_id, body.interface_b_id]),
            )
        )
        if existing.scalar_one_or_none() is not None:
            raise HTTPException(status_code=409, detail="a link already exists between these interfaces")

        link = Link(interface_a_id=body.interface_a_id, interface_b_id=body.interface_b_id, notes=body.notes)
        session.add(link)
        await session.commit()

        result = await session.execute(
            select(Link)
            .options(
                selectinload(Link.interface_a).selectinload(Interface.device),
                selectinload(Link.interface_b).selectinload(Interface.device),
            )
            .where(Link.id == link.id)
        )
        return _link_out(result.scalar_one())


@router.get("/links", response_model=list[LinkOut])
async def list_links():
    async with async_session() as session:
        result = await session.execute(
            select(Link).options(
                selectinload(Link.interface_a).selectinload(Interface.device),
                selectinload(Link.interface_b).selectinload(Interface.device),
            )
        )
        return [_link_out(link) for link in result.scalars().all()]


@router.delete("/links/{link_id}", status_code=204)
async def delete_link(link_id: uuid.UUID):
    async with async_session() as session:
        link = await session.get(Link, link_id)
        if link is None:
            raise HTTPException(status_code=404, detail="link not found")
        await session.delete(link)
        await session.commit()
