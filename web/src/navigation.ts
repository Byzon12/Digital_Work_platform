import { useSyncExternalStore } from 'react'

const key = 'dwp.navigation.v1'
const changed = 'dwp-navigate'
export const slug = (label: string) => label.toLowerCase().replace(/ & /g, '-').replace(/ /g, '-').replace(/:/g, '/')
const snapshot = () => location.pathname + location.search + location.hash
function subscribe(refresh: () => void) {
  window.addEventListener('popstate', refresh)
  window.addEventListener(changed, refresh)
  return () => {
    window.removeEventListener('popstate', refresh)
    window.removeEventListener(changed, refresh)
  }
}
export function useRoute() {
  return useSyncExternalStore(subscribe, snapshot)
}

export function navigateRoute(path: string, replace = false) {
  if (!path.startsWith('/') || path.startsWith('//') || path.includes('\\')) return
  if (path === snapshot()) return
  history[replace ? 'replaceState' : 'pushState']({owner: history.state?.owner}, '', path)
  window.dispatchEvent(new Event(changed))
}

export function updateQuery(values: Record<string, string | null>, replace = true) {
  const url = new URL(location.href)
  for (const [name, value] of Object.entries(values)) {
    if (value) url.searchParams.set(name, value)
    else url.searchParams.delete(name)
  }
  navigateRoute(url.pathname + url.search + url.hash, replace)
}

export function useParam(name: string, fallback = '', push = false): [string, (s: string) => void] {
  useRoute()
  const value = new URLSearchParams(location.search).get(name) ?? fallback
  return [value, s => updateQuery({[name]: s === fallback ? null : s}, !push)]
}

export function forgetRoute() {
  localStorage.removeItem(key)
  sessionStorage.removeItem(key)
  for (const name of Object.keys(sessionStorage)) {
    if (name.startsWith('dwp.tasking.')) sessionStorage.removeItem(name)
  }
}

// Only the path survives browser closure. Keep filters and search terms tab-local.
export function destination(owner: string, fallback: string): string {
  let saved: {owner?: string; path?: string} = {}
  try { saved = JSON.parse(sessionStorage.getItem(key) || localStorage.getItem(key) || '{}') || {} }
  catch { forgetRoute() }
  if ((history.state?.owner && history.state.owner !== owner) || (saved.owner && saved.owner !== owner)) {
    forgetRoute()
    return fallback
  }
  if (location.pathname !== '/' || location.search) return snapshot()
  return typeof saved.path === 'string' && /^\/[a-z]/.test(saved.path) ? saved.path : fallback
}

export function rememberRoute(owner: string) {
  history.replaceState({owner}, '', snapshot())
  sessionStorage.setItem(key, JSON.stringify({owner, path:snapshot()}))
  localStorage.setItem(key, JSON.stringify({owner, path:location.pathname}))
}
export const sections = {
  worker: ['Overview', 'My tasks', 'Applications', 'Earnings', 'Notifications', 'Messages', 'Profile', 'Settings'],
  employer: ['Overview', 'Post work', 'Projects', 'Talent', 'Applications', 'Submissions', 'Returned work', 'Workforce', 'Finance', 'Notifications', 'Messages', 'Settings'],
}
export type Role = keyof typeof sections
export function sectionFor(role: Role, path = location.pathname) {
  const clean = path.replace(/\/$/, '')
  return sections[role].find(s => clean === '/' + role + '/' + slug(s))
}
export function useSection(role: Role): [string, (s:string) => void] {
  useRoute()
  return [sectionFor(role) ?? 'Overview', label => {
    if (sections[role].includes(label)) navigateRoute('/' + role + '/' + slug(label))
  }]
}
