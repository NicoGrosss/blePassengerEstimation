// All backend access lives here, so an API change only touches this file.

const BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'
).replace(/\/+$/, '')

const POLL_MS = 10_000
const REQUEST_TIMEOUT_MS = 8_000
const RECONNECT_MS = 3_000

export type Snapshot = {
  carriage_id: string
  device_count: number
  filtered_count?: number
  window_sum?: number
  window_count?: number
  crowd_level?: number
  rssi_dbm?: number
  capped?: number
  received_at: string
}

export type LiveStatus = 'connecting' | 'live' | 'reconnecting'

async function getJson<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(BASE_URL + path, {
    signal: AbortSignal.any([signal, AbortSignal.timeout(REQUEST_TIMEOUT_MS)]),
  })
  if (!response.ok) throw new Error(`Request failed: ${response.status}`)
  return response.json()
}

export function fetchCarriages(signal: AbortSignal) {
  return getJson<Snapshot[]>('/api/v1/carriages', signal)
}

/** The last hour, oldest first. */
export async function fetchLastHour(id: string, signal: AbortSignal) {
  const to = Date.now()
  const query = new URLSearchParams({
    from: new Date(to - 60 * 60_000).toISOString(),
    to: new Date(to).toISOString(),
    // An hour is about 360 rows, and the API returns only 100 by default.
    limit: '1000',
  })
  const path = `/api/v1/carriages/${encodeURIComponent(id)}/history?${query}`
  return (await getJson<{ snapshots: Snapshot[] }>(path, signal)).snapshots
}

/** Runs `load` now and then 10 s after each attempt ends. Returns a stop function. */
export function poll<T>(
  load: (signal: AbortSignal) => Promise<T>,
  onData: (data: T) => void,
  onError: () => void,
) {
  const controller = new AbortController()
  let timer: number | undefined

  async function run() {
    try {
      const data = await load(controller.signal)
      if (!controller.signal.aborted) onData(data)
    } catch {
      if (!controller.signal.aborted) onError()
    }
    if (!controller.signal.aborted) timer = window.setTimeout(run, POLL_MS)
  }

  run()
  return () => {
    controller.abort()
    clearTimeout(timer)
  }
}

/** Live updates for one carriage, reconnecting after a drop. Returns a stop function. */
export function subscribe(
  id: string,
  onSnapshot: (snapshot: Snapshot | null) => void,
  onStatus: (status: LiveStatus) => void,
) {
  const url = `${BASE_URL.replace(/^http/, 'ws')}/ws/carriages/${encodeURIComponent(id)}`
  let socket: WebSocket
  let timer: number | undefined

  function connect() {
    socket = new WebSocket(url)
    socket.onmessage = (event) => {
      onStatus('live')
      onSnapshot(JSON.parse(event.data).data)
    }
    socket.onclose = () => {
      onStatus('reconnecting')
      timer = window.setTimeout(connect, RECONNECT_MS)
    }
  }

  connect()
  return () => {
    clearTimeout(timer)
    socket.onmessage = null
    socket.onclose = null
    socket.close()
  }
}
