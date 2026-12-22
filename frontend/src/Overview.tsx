import { useEffect, useState } from 'react'
import { fetchCarriages, poll, type Snapshot } from './api'
import { CarriageDrawing, LastUpdate, Occupancy } from './Carriage'
import { deviceLabel, isStale, useNow } from './format'

export function Overview() {
  const [carriages, setCarriages] = useState<Snapshot[]>()
  const [failed, setFailed] = useState(false)
  const now = useNow()

  useEffect(
    () =>
      poll(
        fetchCarriages,
        (data) => {
          setCarriages(data)
          setFailed(false)
        },
        () => setFailed(true),
      ),
    [],
  )

  return (
    <main>
      <h1>Carriages</h1>
      <p className="muted">
        Each window shows the average number of BLE addresses meeting the RSSI threshold over up to three scans.
        The count below includes weak signals.
      </p>
      <p className="notice" role="status">
        {failed &&
          `Can’t reach the server. ${carriages ? 'Showing the last known counts. ' : ''}Retrying every 10 seconds.`}
      </p>

      {!carriages && !failed && <p>Loading carriages…</p>}
      {carriages?.length === 0 && (
        <p>No data yet. Carriages appear here once their scanner sends a first count.</p>
      )}
      {carriages && carriages.length > 0 && (
        <ul className="carriages">
          {carriages.map((carriage) => (
            <li key={carriage.carriage_id}>
              <a href={`#/carriages/${encodeURIComponent(carriage.carriage_id)}`}>
                <CarriageDrawing
                  snapshot={carriage}
                  stale={isStale(carriage.received_at, now)}
                />
                <span className="name">{carriage.carriage_id}</span>
                <Occupancy snapshot={carriage} now={now} />
                <span>
                  {carriage.device_count} {deviceLabel(carriage.device_count)}
                </span>
                <LastUpdate snapshot={carriage} now={now} />
              </a>
            </li>
          ))}
        </ul>
      )}
    </main>
  )
}
