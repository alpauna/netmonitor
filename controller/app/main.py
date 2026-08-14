import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db import init_db
from app.routers import agents, dashboard_ws, monitors, tests, topology, vpn
from app.scheduler import reconcile_scheduled_tests, scheduler, sweep_offline_agents
from app.wireguard import reconcile_peers

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await reconcile_peers()
    scheduler.start()
    await reconcile_scheduled_tests()
    scheduler.add_job(
        sweep_offline_agents,
        trigger="interval",
        seconds=settings.offline_sweep_interval_seconds,
        args=[settings.heartbeat_timeout_seconds],
        id="offline-sweep",
    )
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title="NetMonitor Controller", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(agents.router)
app.include_router(agents.ws_router)
app.include_router(tests.router)
app.include_router(monitors.router)
app.include_router(vpn.router)
app.include_router(topology.router)
app.include_router(dashboard_ws.router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}
