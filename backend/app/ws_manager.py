from typing import Callable, List

from fastapi import WebSocket


class Connection:
    def __init__(self, websocket: WebSocket, org_id: str, role: str):
        self.websocket = websocket
        self.org_id = org_id
        self.role = role


class ConnectionManager:
    """In-memory websocket registry for the live episode feed.

    Fine for a single backend process. If you scale to multiple backend
    replicas, replace the in-process list with a Redis pub/sub channel that
    every replica subscribes to and fans out from.
    """

    def __init__(self) -> None:
        self._connections: List[Connection] = []

    async def connect(self, websocket: WebSocket, org_id: str, role: str) -> Connection:
        await websocket.accept()
        conn = Connection(websocket, org_id, role)
        self._connections.append(conn)
        return conn

    def disconnect(self, conn: Connection) -> None:
        if conn in self._connections:
            self._connections.remove(conn)

    async def broadcast(self, payload: dict, can_view: Callable[[str, str], bool]) -> None:
        """can_view(org_id, role) -> bool decides which connections receive the event."""
        stale = []
        for conn in self._connections:
            if not can_view(conn.org_id, conn.role):
                continue
            try:
                await conn.websocket.send_json(payload)
            except Exception:
                stale.append(conn)
        for conn in stale:
            self.disconnect(conn)


manager = ConnectionManager()
