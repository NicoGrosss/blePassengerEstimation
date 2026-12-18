# Backend

FastAPI receives carriage snapshots from Mosquitto, stores them in SQLite, and
serves the latest and historical data to the frontend.

## Run

Start the MQTT broker from the repository root:

```bash
docker compose up -d
```

Then start the API from this directory:

```bash
uv sync
uv run fastapi dev src/main.py
```

Copy `.env.sample` to `.env` and adjust the values for your setup. Pydantic
Settings loads `.env` from the backend directory and validates the setting
types; environment variables already set by the shell take precedence.

The API listens on `http://localhost:8000`. Configure `MQTT_HOST` and
`MQTT_PORT` if the broker is not at `localhost:1883`. `DATABASE_PATH` can be
used to override the default `data/occupancy.sqlite3` database file.

## HTTP API

- `GET /api/v1/carriages` lists each carriage's latest device count and receive
  time.
- `GET /api/v1/carriages/{carriage_id}/current` returns the latest snapshot, or
  `404` if no snapshot has been received.
- `GET /api/v1/carriages/{carriage_id}/history?from={ISO-8601}&to={ISO-8601}&limit=100`
  returns snapshots in ascending time order. `from` and `to` are optional UTC
  timestamps; `limit` is between 1 and 1000.

Example snapshot:

```json
{
  "id": 1,
  "carriage_id": "CARRIAGE_00",
  "device_count": 4,
  "received_at": "2026-12-15T14:30:00.000Z"
}
```

## WebSocket

Connect to `/ws/carriages/{carriage_id}`. The server first sends the latest
snapshot (or `data: null` if none exists), then sends each new snapshot:

```json
{
  "type": "occupancy_update",
  "data": {
    "id": 2,
    "carriage_id": "CARRIAGE_00",
    "device_count": 5,
    "received_at": "2026-12-15T14:30:10.000Z"
  }
}
```

The backend subscribes to `passengers/+/devices` and validates that the incoming
`count` is at least the number of entries in the `devices` list. SQLite stores
only the device count and receive time; individual MAC addresses and RSSI
values are not persisted.