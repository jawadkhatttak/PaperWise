/** Light or dark appearance. Follows the computer's setting until the student chooses. */
import { useEffect, useState } from 'react'

export type Theme = 'light' | 'dark'

/** The same key is read by the small script in index.html, before the page is drawn. */
export const THEME_KEY = 'paperwise.theme'

function current(): Theme {
  return document.documentElement.classList.contains('dark') ? 'dark' : 'light'
}

export function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(current)
  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark')
  }, [theme])
  const toggle = () => {
    const next: Theme = theme === 'dark' ? 'light' : 'dark'
    try {
      localStorage.setItem(THEME_KEY, next)
    } catch {
      /* storage can be blocked; the choice still applies for this visit */
    }
    setTheme(next)
  }
  return [theme, toggle]
}
