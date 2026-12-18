import { useState, type KeyboardEvent, type PointerEvent } from 'react'
import type { Snapshot } from './api'
import { deviceLabel, formatShortTime, formatTime, STALE_MS } from './format'

const MINUTE = 60_000

type Props = { points: Snapshot[]; minutes: number; now: number }

/** The smallest 1, 2 or 5 × 10ⁿ step that covers `max` in at most four steps. */
function tickStep(max: number) {
  for (let power = 1; ; power *= 10) {
    for (const step of [power, 2 * power, 5 * power]) {
      if (step * 4 >= max) return step
    }
  }
}

// Positions are percentages. The SVG stretches to its box, while labels are HTML
// so that text keeps its size at any width.
export function HistoryChart({ points, minutes, now }: Props) {
  const [selectedTime, setSelectedTime] = useState<number>()

  const start = now - minutes * MINUTE
  const visible = points
    .map((point) => ({ time: Date.parse(point.received_at), count: point.device_count }))
    .filter((point) => point.time >= start)

  if (visible.length === 0) {
    return <p>No data in the last {minutes === 60 ? 'hour' : `${minutes} minutes`}.</p>
  }

  const counts = visible.map((point) => point.count)
  const step = tickStep(Math.max(...counts))
  const top = step * Math.max(1, Math.ceil(Math.max(...counts) / step))
  const yTicks = Array.from({ length: top / step + 1 }, (_, i) => i * step)

  const xStep = (minutes === 60 ? 15 : 5) * MINUTE
  const xTicks: number[] = []
  for (let t = Math.ceil(start / xStep) * xStep; t <= now; t += xStep) xTicks.push(t)

  const x = (time: number) => Math.min(100, ((time - start) / (now - start)) * 100)
  const y = (count: number) => 100 - (count / top) * 100

  // Break the line where updates stopped. "h0" makes a lone point show as a dot.
  const path = visible
    .map((point, i) => {
      const gap = i === 0 || point.time - visible[i - 1].time > STALE_MS
      return `${gap ? 'M' : 'L'}${x(point.time)} ${y(point.count)}${gap ? 'h0' : ''}`
    })
    .join('')

  const selectedIndex = visible.findIndex((point) => point.time === selectedTime)
  const selected = visible[selectedIndex]

  function selectNearest(event: PointerEvent<HTMLDivElement>) {
    const box = event.currentTarget.getBoundingClientRect()
    const time = start + ((event.clientX - box.left) / box.width) * (now - start)
    const nearest = visible.reduce((best, point) =>
      Math.abs(point.time - time) < Math.abs(best.time - time) ? point : best,
    )
    setSelectedTime(nearest.time)
  }

  function selectWithKeys(event: KeyboardEvent) {
    const last = visible.length - 1
    const current = selected ? selectedIndex : last
    const target = {
      ArrowLeft: Math.max(0, current - 1),
      ArrowRight: Math.min(last, current + 1),
      Home: 0,
      End: last,
    }[event.key]
    if (target === undefined) return
    event.preventDefault()
    setSelectedTime(visible[target].time)
  }

  return (
    <>
      <p className="readout" aria-live="polite">
        {selected
          ? `${formatTime(selected.time)}: ${selected.count} ${deviceLabel(selected.count)}`
          : 'Detected devices. Hover, tap or use the arrow keys to read a value.'}
      </p>
      <div
        className="plot"
        role="group"
        tabIndex={0}
        aria-label={`Line chart of detected devices, from ${Math.min(...counts)} to ${Math.max(...counts)}. Use the left and right arrow keys to read values.`}
        onPointerDown={selectNearest}
        onPointerMove={selectNearest}
        onPointerLeave={(event) => {
          // Keep the value on screen after a tap.
          if (event.pointerType === 'mouse') setSelectedTime(undefined)
        }}
        onKeyDown={selectWithKeys}
        onBlur={() => setSelectedTime(undefined)}
      >
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          {yTicks.map((tick) => (
            <path key={tick} className={tick === 0 ? 'axis' : 'grid'} d={`M0 ${y(tick)}H100`} />
          ))}
          {selected && <path className="axis" d={`M${x(selected.time)} 0V100`} />}
          <path className="line" d={path} />
        </svg>
        {yTicks.map((tick) => (
          <span key={tick} className="y-label" style={{ top: `${y(tick)}%` }}>
            {tick}
          </span>
        ))}
        {xTicks.map((tick) => (
          <span key={tick} className="x-label" style={{ left: `${x(tick)}%` }}>
            {formatShortTime(tick)}
          </span>
        ))}
        {selected && (
          <span
            className="marker"
            style={{ left: `${x(selected.time)}%`, top: `${y(selected.count)}%` }}
          />
        )}
      </div>
    </>
  )
}
