import { API } from './apiConfig'
let pending: Promise<string | null> | null = null

async function renew(previous: string) {
  const current = localStorage.getItem('dwp.access')
  if (current !== previous) return current
  if (!pending) {
    pending = (async () => {
      const refresh = localStorage.getItem('dwp.refresh')
      if (!refresh) return null
      const result = await fetch(API + '/auth/token/refresh/', {
        method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({refresh})
      })
      if (result.status >= 500 || result.status === 429) throw new Error('Session service unavailable. Please retry.')
      if (localStorage.getItem('dwp.refresh') !== refresh) return localStorage.getItem('dwp.access')
      if (!result.ok) return null
      const pair = await result.json()
      if (localStorage.getItem('dwp.refresh') !== refresh) return localStorage.getItem('dwp.access')
      if (pair.refresh) localStorage.setItem('dwp.refresh', pair.refresh)
      localStorage.setItem('dwp.access', pair.access)
      return pair.access as string
    })().finally(() => { pending = null })
  }
  return pending
}

export async function authorizedFetch(path: string, token: string, init: RequestInit = {}) {
  const send = (access:string) => {
    const headers = new Headers(init.headers)
    headers.set('Authorization', 'Bearer ' + access)
    return fetch(API + path, {...init, headers})
  }
  let access = localStorage.getItem('dwp.access') || token
  let result = await send(access)
  if (result.status === 401) {
    const next = await renew(access)
    if (next) {
      access = next
      result = await send(access)
    }
    if (result.status === 401 && localStorage.getItem('dwp.access') === access) {
      localStorage.removeItem('dwp.access')
      localStorage.removeItem('dwp.refresh')
      window.dispatchEvent(new Event('dwp-expired'))
    }
  }
  return result
}
