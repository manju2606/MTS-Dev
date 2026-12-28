'use client'

import { useEffect } from 'react'
import { refreshSession } from '@/lib/api'

// Every API call goes through this guard, so the sign-in rules live in one place:
// - A call with no login token renews the session first. If that is impossible, it gets a
//   "sign in" answer without reaching the backend, instead of the raw "Not authenticated".
// - A signed-in call that the backend rejects with 401 renews the session once and retries.
//   Only when renewal fails is the stored login cleared and the user sent to sign in.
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

function withToken(init: RequestInit | undefined, token: string): RequestInit {
  const headers = new Headers(init?.headers)
  headers.set('Authorization', `Bearer ${token}`)
  return { ...init, headers }
}

function signInResponse(): Response {
  return new Response(JSON.stringify({ detail: SIGN_IN_MESSAGE }), {
    status: 401,
    headers: { 'Content-Type': 'application/json' },
  })
}

function sendToSignIn(): void {
  localStorage.removeItem('mts_token')
  localStorage.removeItem('mts_refresh')
  if (!window.location.pathname.startsWith('/login')) window.location.assign('/login')
}

export function AuthGuard() {
  useEffect(() => {
    if (window.__mtsFetchGuard) return
    window.__mtsFetchGuard = true
    const original = window.fetch.bind(window)
    // Concurrent 401s share one renewal, so the refresh token is used once per burst.
    let renewing: Promise<string | null> | null = null
    const renew = (): Promise<string | null> => {
      if (!renewing) {
        renewing = refreshSession().finally(() => {
          renewing = null
        })
      }
      return renewing
    }

    window.fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
      const url = urlOf(input)
      if (!url.includes('/api/v1/')) return original(input, init)

      const auth = new Headers(init?.headers).get('Authorization')
      let request = init
      if (auth !== null && EMPTY_TOKEN_HEADERS.has(auth)) {
        const fresh = localStorage.getItem('mts_refresh') ? await renew() : null
        if (!fresh) return signInResponse()
        request = withToken(init, fresh)
      }

      const res = await original(input, request)
      if (res.status !== 401 || auth === null || isAuthEndpoint(url)) return res

      const fresh = await renew()
      if (fresh) return original(input, withToken(request, fresh))
      sendToSignIn()
      return res
    }
  }, [])

  return null
}
