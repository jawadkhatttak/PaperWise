import { useCallback, useEffect, useState } from 'react'
import { getAll, onProgressChange, type StoreName, type Stores } from '../storage/db'

/** Load server data and expose loading and error state. Stale responses are ignored. */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [version, setVersion] = useState(0)
  useEffect(() => {
    let active = true
    setLoading(true)
    setError(null)
    load()
      .then((value) => active && setData(value))
      .catch((e: Error) => active && (setError(e.message), setData(null)))
      .finally(() => active && setLoading(false))
    return () => {
      active = false
    }
    // The caller lists what the request depends on.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, version])
  return { data, error, loading, reload: useCallback(() => setVersion((v) => v + 1), []) }
}

/** Live view of one IndexedDB store. */
export function useStore<N extends StoreName>(store: N) {
  const [records, setRecords] = useState<Stores[N][]>([])
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let active = true
    const refresh = () =>
      getAll(store)
        .then((rows) => active && setRecords(rows))
        .catch(() => active && setError('This browser is blocking local storage, so progress cannot be saved.'))
    refresh()
    const stop = onProgressChange(refresh)
    return () => {
      active = false
      stop()
    }
  }, [store])
  return { records, error }
}
