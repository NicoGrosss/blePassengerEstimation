# Frontend dashboard

Shows how many Bluetooth devices are detected in each MRT carriage. Built with
React, TypeScript and Vite, with plain CSS and a hand-written SVG chart.

The number is a count of detected devices. It is not a headcount, and there is
no crowd level because there is no calibration data yet.

## Setup

You need [Node.js](https://nodejs.org/) and [pnpm](https://pnpm.io/installation),
and a running [backend](../README.md#backend).

```bash
pnpm install
pnpm dev
```

| Command        | What it does                        |
| -------------- | ----------------------------------- |
| `pnpm dev`     | Start the development server        |
| `pnpm build`   | Type-check and build into `dist/`   |
| `pnpm lint`    | Run oxlint                          |
| `pnpm preview` | Serve the production build locally  |

## Configuration

The API base URL defaults to `http://localhost:8000`. To change it, copy the
example file and edit the value:

```bash
cp .env.example .env.local
```

`VITE_API_BASE_URL` must be an absolute `http://` or `https://` URL. The
WebSocket URL is derived from it. Vite reads the value at startup and at build
time, so restart or rebuild after a change.

## How it works

- **Overview** (`#/`) polls the carriage list every 10 seconds.
- **Carriage detail** (`#/carriages/<id>`) gets the live count over a WebSocket,
  which reconnects 3 seconds after a drop. It also polls the last hour of history
  every 10 seconds. The 15 minutes / 1 hour switch only changes what is shown.
- A carriage is **stale**, and drawn with dashed lines, when its last update is
  more than 30 seconds old. This compares the server's timestamp with the
  browser's clock, so both clocks need to be roughly right.
- The chart line breaks where updates stopped for more than 30 seconds.

| File                   | Contents                                    |
| ---------------------- | ------------------------------------------- |
| `src/api.ts`           | All backend access: requests, polling, WebSocket |
| `src/format.ts`        | Clock hook, staleness, time and label formatting |
| `src/App.tsx`          | Chooses the view from the URL hash          |
| `src/Overview.tsx`     | Carriage list                               |
| `src/Detail.tsx`       | Live count and history for one carriage     |
| `src/HistoryChart.tsx` | SVG line chart                              |
| `src/Carriage.tsx`     | Carriage drawing and shared labels          |
