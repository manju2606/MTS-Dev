'use client'

import { useEffect } from 'react'

// Requests that send an empty login token (the helpers build "Bearer " when the token is missing)
// never reach the backend. They get a clear "sign in" error instead of the raw "Not authenticated".
// A backend 401 on a signed-in request clears the stored token and sends the user to sign in.
const EMPTY_TOKEN_HEADERS = new Set(['Bearer ', 'Bearer null', 'Bearer undefined'])
const SIGN_IN_MESSAGE = 'Please sign in to view this data.'

declare global {
  interface Window {
    __mtsFetchGuard?: boolean
  }
}

function urlOf(input: RequestInfo | URL): string {
  if (typeof input === 'string') return input
  if (input instanceof URL) return input.href
  return input.url
}

function isAuthEndpoint(url: string): boolean {
  return url.includes('/api/v1/auth/')
}

export function AuthGuard() {
  useEffect(() => {
    if (window.__mtsFetchGuard) return
    window.__mtsFetchGuard = true
    const original = window.fetch.bind(window)

    window.fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
      const url = urlOf(input)
      if (!url.includes('/api/v1/')) return original(input, init)

      const auth = new Headers(init?.headers).get('Authorization')
      if (auth !== null && EMPTY_TOKEN_HEADERS.has(auth)) {
        return new Response(JSON.stringify({ detail: SIGN_IN_MESSAGE }), {
          status: 401,
          headers: { 'Content-Type': 'application/json' },
        })
      }

      const res = await original(input, init)
      if (res.status === 401 && auth !== null && !isAuthEndpoint(url)) {
        localStorage.removeItem('mts_token')
        if (!window.location.pathname.startsWith('/login')) {
          window.location.assign('/login')
        }
      }
      return res
    }
  }, [])

  return null
}
