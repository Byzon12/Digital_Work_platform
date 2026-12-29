import { useEffect, useState } from 'react'
import { Moon, Sun } from 'lucide-react'
import './theme.css'

export type Appearance = 'system' | 'light' | 'dark'
const key = 'dwp.appearance'
const device = window.matchMedia('(prefers-color-scheme: dark)')
let appearance: Appearance = 'system'

function renderTheme() {
  const dark = appearance === 'system' ? device.matches : appearance === 'dark'
  document.documentElement.dataset.theme = dark ? 'dark' : 'light'
  document.documentElement.style.colorScheme = dark ? 'dark' : 'light'
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', dark ? '#0c1424' : '#f8fafc')
  window.dispatchEvent(new Event('dwp-theme'))
}

export function setAppearance(value: unknown) {
  if (value !== 'light' && value !== 'dark' && value !== 'system') return
  appearance = value
  try { localStorage.setItem(key, value) } catch { /* Private browsing */ }
  renderTheme()
}

try { setAppearance(localStorage.getItem(key) || 'system') } catch { renderTheme() }
device.addEventListener('change', renderTheme)
window.addEventListener('storage', e => { if (e.key === key) setAppearance(e.newValue || 'system') })

export function useAppearanceChange(update: (mode: Appearance) => void) {
  useEffect(() => {
    const changed = () => update(appearance)
    window.addEventListener('dwp-theme', changed)
    return () => window.removeEventListener('dwp-theme', changed)
  }, [update])
}

export function ThemeButton({save}: {save?: (mode: Appearance) => Promise<unknown>}) {
  const [dark, setDark] = useState(document.documentElement.dataset.theme === 'dark')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')
  useAppearanceChange(() => setDark(document.documentElement.dataset.theme === 'dark'))
  const label = dark ? 'Use light mode' : 'Use dark mode'
  async function toggle() {
    const next = dark ? 'light' : 'dark'
    setPending(true)
    setError('')
    try {
      if (save) await save(next)
      setAppearance(next)
    } catch {
      setError('Could not save appearance. Check your connection and retry.')
    } finally { setPending(false) }
  }
  return <>
    <button className="theme-toggle" type="button" title={label} aria-label={label}
      onClick={toggle} disabled={pending}>{dark ? <Sun size={18}/> : <Moon size={18}/>}</button>
    {error && <button type="button" className="theme-failure" role="alert" onClick={() => setError('')}>{error}</button>}
  </>
}
