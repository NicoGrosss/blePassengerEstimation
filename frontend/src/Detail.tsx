import { useEffect, useState } from 'react'
import { fetchLastHour, poll, subscribe, type LiveStatus, type Snapshot } from './api'
import { CarriageDrawing, LastUpdate, Occupancy } from './Carriage'
import { HistoryChart } from './HistoryChart'
import { deviceLabel, isStale, useNow } from './format'

const STATUS_TEXT: Record<LiveStatus, string> = {
  connecting: 'Connecting…',
  live: 'Connected',
  reconnecting: 'Can’t reach the server. Reconnecting…',
}

const RANGES = [
  { minutes: 15, label: '15 minutes' },
  { minutes: 60, label: '1 hour' },
]

export function Detail({ id }: { id: string }) {
  // undefined: nothing received yet. null: the server has no data for this carriage.
  const [snapshot, setSnapshot] = useState<Snapshot | null>()
  const [status, setStatus] = useState<LiveStatus>('connecting')
  const [history, setHistory] = useState<Snapshot[]>()
  const [historyFailed, setHistoryFailed] = useState(false)
  const [minutes, setMinutes] = useState(15)
  const now = useNow()

  useEffect(() => subscribe(id, setSnapshot, setStatus), [id])
  useEffect(
    () =>
      poll(
        (signal) => fetchLastHour(id, signal),
        (data) => {
          setHistory(data)
          setHistoryFailed(false)
        },
        () => setHistoryFailed(true),
      ),
    [id],
  )

  // The live count usually arrives before the next history poll, so add it to the line.
  const points = history && [...history]
  if (points && snapshot && snapshot.received_at > (points.at(-1)?.received_at ?? '')) {
    points.push(snapshot)
  }

  return (
    <main>
      <a className="back" href="#/">
        All carriages
      </a>
      <h1>{id}</h1>

      <section className="summary" aria-label="Live count">
        <CarriageDrawing
          snapshot={snapshot ?? undefined}
          stale={!snapshot || isStale(snapshot.received_at, now)}
        />
        <div>
          {snapshot && (
            <>
              <Occupancy snapshot={snapshot} now={now} detail />
              <p className="count">
                {snapshot.device_count} {deviceLabel(snapshot.device_count)}
              </p>
              <p>
                <LastUpdate snapshot={snapshot} now={now} />
              </p>
            </>
          )}
          {snapshot === null && <p>No data yet for this carriage.</p>}
          <p className={`connection ${status}`} role="status">
            {STATUS_TEXT[status]}
          </p>
        </div>
      </section>

      <section>
        <div className="history-header">
          <h2>Device count history</h2>
          <div className="ranges" role="group" aria-label="Time range">
            {RANGES.map((range) => (
              <button
                key={range.minutes}
                type="button"
                aria-pressed={minutes === range.minutes}
                onClick={() => setMinutes(range.minutes)}
              >
                {range.label}
              </button>
            ))}
          </div>
        </div>
        <p className="notice" role="status">
          {historyFailed && 'Can’t load history. Retrying every 10 seconds.'}
        </p>
        {points && <HistoryChart points={points} minutes={minutes} now={now} />}
        {!points && !historyFailed && <p>Loading history…</p>}
      </section>
    </main>
  )
}
