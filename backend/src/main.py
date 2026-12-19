import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import AwareDatetime, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from src.mqtt_client import run_mqtt_listener
from src.storage import SQLiteStore


logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    mqtt_host: str = "localhost"
    mqtt_port: int = Field(default=1883, ge=1, le=65535)
    database_path: Path = Path("data/occupancy.sqlite3")


settings = Settings()
DATABASE_PATH = settings.database_path.expanduser()
MQTT_HOST = settings.mqtt_host
MQTT_PORT = settings.mqtt_port


class ConnectionManager:
    def __init__(self) -> None:
        self.connections: dict[str, set[WebSocket]] = {}

    async def connect(self, carriage_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self.connections.setdefault(carriage_id, set()).add(websocket)

    def disconnect(self, carriage_id: str, websocket: WebSocket) -> None:
        carriage_connections = self.connections.get(carriage_id)
        if carriage_connections is None:
            return
        carriage_connections.discard(websocket)
        if not carriage_connections:
            del self.connections[carriage_id]

    async def broadcast(self, snapshot: dict[str, str | int]) -> None:
        carriage_id = str(snapshot["carriage_id"])
        message = {"type": "occupancy_update", "data": snapshot}
        for websocket in tuple(self.connections.get(carriage_id, ())):
            try:
                await websocket.send_json(message)
            except (RuntimeError, WebSocketDisconnect):
                logger.info("Removing disconnected WebSocket for %s", carriage_id)
                self.disconnect(carriage_id, websocket)


snapshot_store = SQLiteStore(DATABASE_PATH)
manager = ConnectionManager()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    snapshot_store.initialize()
    mqtt_task: asyncio.Task[None] = asyncio.create_task(
        run_mqtt_listener(
            snapshot_store,
            manager.broadcast,
            MQTT_HOST,
            MQTT_PORT,
        )
    )
    try:
        yield
    finally:
        mqtt_task.cancel()
        with suppress(asyncio.CancelledError):
            await mqtt_task


app = FastAPI(title="BLE Passenger Estimation API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def read_root():
    return {"Hello": "World"}


@app.get("/api/v1/carriages")
def list_carriages() -> list[dict[str, str | int]]:
    return snapshot_store.list_carriages()


@app.get("/api/v1/carriages/{carriage_id}/current")
def get_current(carriage_id: str) -> dict[str, str | int]:
    snapshot = snapshot_store.get_current(carriage_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="No snapshot for this carriage")
    return snapshot


@app.get("/api/v1/carriages/{carriage_id}/history")
def get_history(
    carriage_id: str,
    from_time: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    to_time: Annotated[AwareDatetime | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
) -> dict[str, str | int | list[dict[str, str | int]]]:
    if from_time is not None and to_time is not None and from_time > to_time:
        raise HTTPException(
            status_code=422,
            detail="'from' must be earlier than or equal to 'to'",
        )
    return {
        "carriage_id": carriage_id,
        "snapshots": snapshot_store.get_history(carriage_id, from_time, to_time, limit),
        "limit": limit,
    }


@app.websocket("/ws/carriages/{carriage_id}")
async def carriage_updates(websocket: WebSocket, carriage_id: str) -> None:
    await manager.connect(carriage_id, websocket)
    try:
        await websocket.send_json(
            {"type": "snapshot", "data": snapshot_store.get_current(carriage_id)}
        )
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(carriage_id, websocket)
