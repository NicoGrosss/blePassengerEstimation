import { useSyncExternalStore } from 'react'
import { Detail } from './Detail'
import { Overview } from './Overview'

function subscribeToHash(onChange: () => void) {
  window.addEventListener('hashchange', onChange)
  return () => window.removeEventListener('hashchange', onChange)
}

/** The carriage ID from "#/carriages/<id>", or undefined for the overview. */
function readCarriageId() {
  const encoded = window.location.hash.match(/^#\/carriages\/([^/]+)$/)?.[1]
  try {
    return encoded && decodeURIComponent(encoded)
  } catch {
    return undefined
  }
}

export default function App() {
  const id = useSyncExternalStore(subscribeToHash, readCarriageId)
  return id ? <Detail key={id} id={id} /> : <Overview />
}
