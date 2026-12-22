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
    """Keep the original two-value interface for count-only consumers."""
    carriage_id, count, _ = parse_message(topic, payload)
    return carriage_id, count


def parse_message(topic: str, payload: bytes) -> tuple[str, int, dict[str, int]]:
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
    estimate = {}
    if "window_sum" in data:
        for name in ("filtered_count", "window_sum", "window_count", "crowd_level", "rssi_dbm", "capped"):
            value = data.get(name)
            if type(value) is not int:
                raise ValueError(f"Invalid occupancy field: {name}")
            estimate[name] = value
        n = estimate["window_count"]
        total = estimate["window_sum"]
        filtered = estimate["filtered_count"]
        level = estimate["crowd_level"]
        if not (
            0 <= filtered <= count <= 512
            and 0 <= n <= 3
            and 0 <= total <= n * 512
            and -1 <= level <= 3
            and -127 <= estimate["rssi_dbm"] <= 20
            and estimate["capped"] in (0, 1)
        ):
            raise ValueError("Invalid occupancy estimate")
        if level >= 0 and (
            n == 0 or estimate["capped"] or count == 0
            or not filtered <= total <= filtered + (n - 1) * 512
        ):
            raise ValueError("Inconsistent occupancy window")
    return carriage_id, count, estimate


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
                        carriage_id, count, estimate = parse_message(
                            str(message.topic), bytes(message.payload)
                        )
                    except ValueError:
                        logger.warning(
                            "Ignoring invalid MQTT message on topic %s",
                            message.topic,
                            exc_info=True,
                        )
                        continue

                    snapshot = store.add_snapshot(carriage_id, count, estimate=estimate)
                    await on_snapshot(snapshot)
        except asyncio.CancelledError:
            raise
        except (aiomqtt.MqttError, OSError):
            logger.exception("MQTT connection failed; retrying in 5 seconds")
            await asyncio.sleep(5)
