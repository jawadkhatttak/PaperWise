/** Class and subject selection (saved in localStorage) and the server catalogue. */
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import type { ClassLevel, Meta } from '../api/types'

export interface Preferences {
  classLevel: ClassLevel
  subject: string
}

const KEY = 'paperwise.preferences'
const DEFAULTS: Preferences = { classLevel: 9, subject: 'chemistry' }

export function loadPreferences(): Preferences {
  try {
    const stored = JSON.parse(localStorage.getItem(KEY) ?? '{}')
    return {
      classLevel: stored.classLevel === 10 ? 10 : 9,
      subject: typeof stored.subject === 'string' ? stored.subject : DEFAULTS.subject,
    }
  } catch {
    return DEFAULTS
  }
}

interface AppState {
  meta: Meta | null
  error: string | null
  reload: () => void
  prefs: Preferences
  setPrefs: (changes: Partial<Preferences>) => void
}

const Context = createContext<AppState | null>(null)

export function AppProvider({ children }: { children: ReactNode }) {
  const [meta, setMeta] = useState<Meta | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [prefs, setState] = useState(loadPreferences)

  const reload = useCallback(() => {
    setError(null)
    api.meta().then(setMeta).catch((e: Error) => setError(e.message))
  }, [])
  useEffect(reload, [reload])

  const setPrefs = useCallback((changes: Partial<Preferences>) => {
    setState((current) => {
      const next = { ...current, ...changes }
      try {
        localStorage.setItem(KEY, JSON.stringify(next))
      } catch {
        /* storage can be blocked; the choice still applies for this visit */
      }
      return next
    })
  }, [])

  return <Context.Provider value={{ meta, error, reload, prefs, setPrefs }}>{children}</Context.Provider>
}

export function useApp(): AppState {
  const value = useContext(Context)
  if (!value) throw new Error('useApp must be used inside AppProvider')
  return value
}

/** The catalogue narrowed to the selected class and subject. */
export function useScope() {
  const { meta, prefs } = useApp()
  const scope = { class_level: prefs.classLevel, subject: prefs.subject }
  const chapters = meta?.chapters.filter((c) => c.class_level === prefs.classLevel && c.subject === prefs.subject) ?? []
  return { scope, chapters }
}
