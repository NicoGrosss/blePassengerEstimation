# BLE passenger estimation
## Purpose
The goal is to use a raspberry pi pico 2w and its bluetooth module to check how
many bluetooth devices are nearby. This information will be used to estimate how
many people are nearby and derived from this, how full an MRT carriage is.

## Project Structure

```text
├── freeRTOS_basics/
│   └── FreeRTOS code (basic exercises, not used in the project)
├── micropython/
│   ├── ble_scanner.py
│   ├── occupancy_estimator.py
│   └── config.example.py
├── frontend/
│   └── Data visualization dashboard
├── backend/
│   └── MQTT message processing, data storage, and RESTful API
├── docker-compose.yaml
├── mosquitto.conf
└── README.md
```

## Backend

The backend is developed using **Python** and **FastAPI**. It handles MQTT message processing, data storage, and provides RESTful APIs for the frontend.

Python dependencies and virtual environments are managed using [uv](https://docs.astral.sh/uv/).

### Setup

Make sure [uv](https://docs.astral.sh/uv/getting-started/installation/) is installed.

```bash
cd backend
uv sync
```

### Run

```bash
uv run fastapi dev src/main.py
```

## Frontend

The frontend provides a dashboard for visualizing real-time carriage occupancy and historical data.

It is developed using **React** and **TypeScript**, with **pnpm** for package management.

### Setup

Make sure [Node.js](https://nodejs.org/) and [pnpm](https://pnpm.io/installation) are installed.

```bash
cd frontend
pnpm install
```

### Run

```bash
pnpm dev
```

## Infra

Infrastructure services are managed using **Docker Compose**.

Currently, it only provides the MQTT Broker (Mosquitto)

### Start Services

Make sure [Docker](https://docs.docker.com/get-docker/) and Docker Compose are installed.

```bash
docker compose up -d
```

## Pico Setup
The Pico code needs the `umqtt.simple` package, which may not be included in the MicroPython firmware. With the Pico connected over USB, install it using [mpremote](https://docs.micropython.org/en/latest/reference/mpremote.html):
```bash
uvx mpremote mip install umqtt.simple
```

1. Start the MQTT broker with `docker compose up -d` from the repository root.
2. Copy `micropython/config.example.py` to `micropython/config.py`. Set `SSID`
   and `PW` to your Wi-Fi credentials. Set `MQTT_ADDRESS` to the broker's LAN
   IP address (not `localhost` on the Pico) and `MQTT_PORT` to `1883` for the
   supplied Docker configuration. Keep `config.py` private.
3. Set a unique `DEVICE_NAME` in `micropython/ble_scanner.py` for each carriage.
4. In Thonny, save `config.py` and `occupancy_estimator.py` in the Pico's root
   directory. Run `ble_scanner.py` on the Pico. For automatic startup, back up
   any existing `main.py` and save the scanner on the board as `main.py`.
   When upgrading, update both the scanner and the estimator together.
5. Start the backend and frontend as described above. After the first
   completed scan, look for your `DEVICE_NAME` on the dashboard.

## RSSI occupancy estimate

To adjust the RSSI cutoff, averaging window or crowding thresholds, edit
`RSSI_DBM`, `WINDOWS` or `BOUNDARIES` in `micropython/occupancy_estimator.py`.
The backend currently accepts up to three windows.

The Pico passively scans for 10 seconds per window, using the last valid RSSI
per address. The total includes weak signals. The occupancy estimate counts
addresses at or above −70 dBm and averages the most recent three windows.
During startup the first one or two windows supply the average.

| Mean filtered count | Level | Label |
| --- | --- | --- |
| Below 65 | 0 | Sparse |
| 65 to below 110 | 1 | Moderate |
| 110 to below 130 | 2 | Crowded |
| 130 or higher | 3 | Very crowded |

These are experimental thresholds from a chest-height MRT trial. Recalibrate
for different mounting positions. BLE addresses do not identify individual
passengers. A scan with no valid RSSI or more than 512 unique addresses
reports level −1. Such scans occupy a window but are excluded from the mean.

## MQTT data structure

Topic `passengers/<device_name>/devices` (for example `passengers/CARRIAGE_00/devices`).

```json
{
  "count": 2,
  "devices": [{"mac": "00:00:00:00:00:01", "rssi": -70}, {"mac": "00:00:00:00:00:02", "rssi": -78}],
  "filtered_count": 1,
  "rssi_dbm": -70,
  "window_sum": 3,
  "window_count": 3,
  "crowd_level": 0,
  "capped": 0
}
```

The device list is limited to 200 entries after counting. When `capped` is 1,
`count` is a lower bound. The dashboard retains the raw device count and its
history. It displays the occupancy level separately, with the current filtered
count and `window_sum / window_count` in the detail view. The backend adds a
nullable column on startup and accepts old messages without an estimate.

Run the estimator and storage tests from `backend/` with
`uv run python -m unittest discover -s tests`. From `frontend/`, run
`pnpm build` and `pnpm lint`.
