import { useEffect, useState } from 'react'

export const STALE_MS = 30_000

/** The current time, updated every second so ages and staleness advance without new data. */
export function useNow() {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])
  return now
}

export function isStale(receivedAt: string, now: number) {
  return now - Date.parse(receivedAt) > STALE_MS
}

export function formatAge(receivedAt: string, now: number) {
  const seconds = Math.max(0, Math.floor((now - Date.parse(receivedAt)) / 1000))
  if (seconds < 60) return `${seconds} s ago`
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`
  if (seconds < 86_400) return `${Math.floor(seconds / 3600)} h ago`
  return `${Math.floor(seconds / 86_400)} d ago`
}

const clock = new Intl.DateTimeFormat('en-GB', { timeStyle: 'medium' })
const shortClock = new Intl.DateTimeFormat('en-GB', { timeStyle: 'short' })

export const formatTime = (time: string | number) => clock.format(new Date(time))
export const formatShortTime = (time: number) => shortClock.format(time)

export function deviceLabel(count: number) {
  return count === 1 ? 'detected device' : 'detected devices'
}
