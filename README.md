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
│   └── ble_scanner.py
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

## MQTT Data Structure

- topic: passenger/<carriage_number>
- content:
    ```json
    {"count": TOTAL_NUMBER_OF_DEVICES, 
    "devices": [{"mac": "MAC_ADDRESS", "rssi": int}, ...]}
    ```