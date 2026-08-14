from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.ws_hub import hub

router = APIRouter()


@router.websocket("/ws/dashboard")
async def dashboard_ws(websocket: WebSocket):
    await websocket.accept()
    hub.register_dashboard(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        hub.unregister_dashboard(websocket)
