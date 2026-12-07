import { useEffect, useState } from 'react'
import { api } from './api'
import type { LegalField } from './types'

/** Load a GET endpoint. Returns data, error and a reload function. */
export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(!!path)
  const [tick, setTick] = useState(0)

  useEffect(() => {
    if (!path) return
    let cancelled = false
    setLoading(true)
    setError(null)
    api<T>(path)
      .then((d) => !cancelled && setData(d))
      .catch((e: Error) => !cancelled && setError(e.message))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [path, tick])

  return { data, error, loading, reload: () => setTick((t) => t + 1), setData }
}

let fieldsCache: Promise<LegalField[]> | null = null
let countiesCache: Promise<string[]> | null = null

export function useLegalFields() {
  const [fields, setFields] = useState<LegalField[]>([])
  useEffect(() => {
    fieldsCache ??= api<LegalField[]>('legal-fields/', { auth: false }).catch(() => ((fieldsCache = null), []))
    fieldsCache.then(setFields)
  }, [])
  return fields
}

export function useCounties() {
  const [counties, setCounties] = useState<string[]>([])
  useEffect(() => {
    countiesCache ??= api<string[]>('counties/', { auth: false }).catch(() => ((countiesCache = null), []))
    countiesCache.then(setCounties)
  }, [])
  return counties
}
