import asyncio
import json
import logging
from collections.abc import Awaitable, Callable

import aiomqtt

from src.storage import SQLiteStore


logger = logging.getLogger(__name__)
MQTT_TOPIC = "passengers/+/devices"
SnapshotHandler = Callable[[dict[str, str | int]], Awaitable[None]]


def parse_snapshot(topic: str, payload: bytes) -> tuple[str, int]:
    parts = topic.split("/")
    if len(parts) != 3 or parts[0] != "passengers" or parts[2] != "devices":
        raise ValueError("Unexpected MQTT topic")
    carriage_id = parts[1]
    if not carriage_id:
        raise ValueError("MQTT topic is missing a carriage ID")

    try:
        data = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("MQTT payload must be valid UTF-8 JSON") from error

    if not isinstance(data, dict):
        raise ValueError("MQTT payload must be a JSON object")
    count = data.get("count")
    devices = data.get("devices")
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        raise ValueError("Payload count must be a non-negative integer")
    if not isinstance(devices, list) or len(devices) > count:
        raise ValueError("Payload count must be at least the devices list length")
    for device in devices:
        if (
            not isinstance(device, dict)
            or not isinstance(device.get("mac"), str)
            or isinstance(device.get("rssi"), bool)
            or not isinstance(device.get("rssi"), int)
        ):
            raise ValueError("Each device must contain a MAC string and integer RSSI")
    return carriage_id, count


async def run_mqtt_listener(
    store: SQLiteStore,
    on_snapshot: SnapshotHandler,
    hostname: str,
    port: int,
) -> None:
    while True:
        try:
            async with aiomqtt.Client(hostname=hostname, port=port) as client:
                await client.subscribe(MQTT_TOPIC)
                logger.info(
                    "Subscribed to MQTT topic %s at %s:%s", MQTT_TOPIC, hostname, port
                )
                async for message in client.messages:
                    try:
                        carriage_id, count = parse_snapshot(
                            str(message.topic), bytes(message.payload)
                        )
                    except ValueError:
                        logger.warning(
                            "Ignoring invalid MQTT message on topic %s",
                            message.topic,
                            exc_info=True,
                        )
                        continue

                    snapshot = store.add_snapshot(carriage_id, count)
                    await on_snapshot(snapshot)
        except asyncio.CancelledError:
            raise
        except (aiomqtt.MqttError, OSError):
            logger.exception("MQTT connection failed; retrying in 5 seconds")
            await asyncio.sleep(5)
