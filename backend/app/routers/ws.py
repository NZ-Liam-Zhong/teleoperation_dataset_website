from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import User
from app.security import decode_access_token
from app.ws_manager import manager

router = APIRouter(tags=["ws"])


@router.websocket("/ws/feed")
async def episode_feed(websocket: WebSocket, token: str = Query(...)):
    # A close code is only delivered to the browser as a real WS close frame
    # if the handshake was accepted first -- closing before accept() just
    # surfaces as a bare HTTP 403 to the client with no code at all, which
    # the frontend can't distinguish from a network failure. So: always
    # accept, then close with a code if auth actually fails.
    payload = decode_access_token(token)
    if not payload:
        await websocket.accept()
        await websocket.close(code=4401)
        return

    db: Session = SessionLocal()
    try:
        user = db.query(User).filter(User.id == payload.get("sub")).first()
        if not user:
            await websocket.accept()
            await websocket.close(code=4401)
            return
        org_id, role = user.org_id, user.role.value
    finally:
        db.close()

    conn = await manager.connect(websocket, org_id, role)
    try:
        while True:
            # Clients don't need to send anything; just keep the socket open
            # and drain any pings/keepalives the browser sends.
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        # Any exception (not just a clean disconnect) must still deregister
        # the connection, or broadcast() keeps trying to send to a dead
        # socket on every future episode event until a send happens to fail.
        manager.disconnect(conn)
