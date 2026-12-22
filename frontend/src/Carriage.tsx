import type { Snapshot } from './api'
import { formatAge, formatTime, isStale } from './format'

function estimate(snapshot?: Snapshot) {
  if (!snapshot) return
  const { crowd_level: level, window_count: n, window_sum: sum } = snapshot
  if (level === undefined || level < 0 || !n || sum === undefined || snapshot.capped) return
  return { level, average: (sum / n).toFixed(1) }
}

export function CarriageDrawing({ snapshot, stale }: { snapshot?: Snapshot; stale: boolean }) {
  const result = estimate(snapshot)
  return (
    <svg className={stale ? 'carriage stale' : 'carriage'} data-level={stale ? undefined : result?.level} viewBox="0 0 240 124" aria-hidden="true">
      <g className="body">
        <rect x="12" y="10" width="216" height="86" rx="12" />
        <path d="M12 80H228" />
        <rect x="22" y="26" width="26" height="28" rx="4" />
        <rect x="192" y="26" width="26" height="28" rx="4" />
        <path d="M56 96V24H80V96M68 24V96M160 96V24H184V96M172 24V96" />
        <rect x="84" y="20" width="72" height="54" rx="4" />
        <circle cx="48" cy="106" r="8" />
        <circle cx="72" cy="106" r="8" />
        <circle cx="168" cy="106" r="8" />
        <circle cx="192" cy="106" r="8" />
      </g>
      <path d="M0 114H240" />
      <text x="120" y="47" textAnchor="middle">
        {result?.average ?? '—'}
      </text>
      <text className="avg-label" x="120" y="62" textAnchor="middle">Filtered avg.</text>
    </svg>
  )
}

export function LastUpdate({ snapshot, now }: { snapshot: Snapshot; now: number }) {
  return (
    <span className="muted">
      {isStale(snapshot.received_at, now) && <strong>Stale. </strong>}
      Updated{' '}
      <time dateTime={snapshot.received_at} title={new Date(snapshot.received_at).toLocaleString('en-GB')}>
        {formatTime(snapshot.received_at)}
      </time>
      , {formatAge(snapshot.received_at, now)}
    </span>
  )
}

const crowdLabels = ['Sparse', 'Moderate', 'Crowded', 'Very crowded']

export function Occupancy({ snapshot, now, detail = false }: { snapshot: Snapshot; now: number; detail?: boolean }) {
  if (snapshot.crowd_level === undefined) return <span className="muted">No crowding estimate</span>
  const result = estimate(snapshot)
  if (!result) {
    return <span className="muted">{snapshot.capped ? 'Scan capacity exceeded' : 'No valid RSSI'}</span>
  }
  const { level, average } = result
  const stale = isStale(snapshot.received_at, now)
  const n = snapshot.window_count
  return (
    <span className="occupancy">
      <strong data-level={stale ? undefined : level}>{stale && 'Last known: '}{crowdLabels[level]}</strong>
      {!detail && <span className="sr-only">Filtered average {average}</span>}
      {detail && (
        <span className="occupancy-stats">
          <span>At or above {snapshot.rssi_dbm} dBm <b>{snapshot.filtered_count}</b></span>
          <span>Average · {n} {n === 1 ? 'scan' : 'scans'} <b>{average}</b></span>
        </span>
      )}
    </span>
  )
}
