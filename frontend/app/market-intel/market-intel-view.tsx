'use client'

import { useCallback, useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { NavBar } from '@/components/nav-bar'
import { getMarketIntel, getMe, getRegimeCurrent, type MarketIntel, type Regime } from '@/lib/api'

const REFRESH_MS = 60_000
const pct = (v: number) => `${v >= 0 ? '+' : ''}${v.toFixed(2)}%`

function Panel({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
      <h2 className="text-sm font-semibold">{title}</h2>
      {note && <p className="mt-1 text-xs text-gray-500">{note}</p>}
      <div className="mt-3">{children}</div>
    </section>
  )
}

function MoveTable({ rows }: { rows: MarketIntel['indices'] }) {
  return (
    <table className="w-full text-left text-xs">
      <thead className="text-gray-500"><tr><th className="p-1">Index</th><th className="p-1">Close</th><th className="p-1">Change</th></tr></thead>
      <tbody>
        {rows.map(r => (
          <tr key={r.name} className="border-t border-gray-100 dark:border-gray-800">
            <td className="p-1">{r.name}</td>
            <td className="p-1">{r.close ?? '—'}</td>
            <td className={`p-1 ${r.pct_change >= 0 ? 'text-green-700' : 'text-red-700'}`}>{pct(r.pct_change)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export default function MarketIntelView() {
  const router = useRouter()
  const [token, setToken] = useState('')
  const [data, setData] = useState<MarketIntel | null>(null)
  const [regime, setRegime] = useState<Regime | null>(null)
  const [err, setErr] = useState('')
  const [updated, setUpdated] = useState('')

  const load = useCallback((t: string) => {
    getMarketIntel(t)
      .then(d => { setData(d); setErr(''); setUpdated(new Date().toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour12: false })) })
      .catch(e => setErr(e instanceof Error ? e.message : 'Failed to load market data'))
    getRegimeCurrent(t).then(r => { if ('trend' in r) setRegime(r) }).catch(() => setRegime(null))
  }, [])

  useEffect(() => {
    const t = localStorage.getItem('mts_token')
    if (!t) { router.replace('/login'); return }
    setToken(t)
    getMe(t).catch(() => undefined)
    load(t)
  }, [router, load])

  useEffect(() => {
    if (!token) return
    const id = setInterval(() => load(token), REFRESH_MS)
    return () => clearInterval(id)
  }, [token, load])

  const b = data?.breadth
  const total = b ? (b.advances ?? 0) + (b.declines ?? 0) + (b.unchanged ?? 0) : 0
  const advShare = b && total ? ((b.advances ?? 0) / total) * 100 : 0

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-950">
      <NavBar active="Market Intelligence" />
      <main className="mx-auto max-w-6xl space-y-4 p-4">
        <header>
          <h1 className="text-lg font-semibold">Market intelligence</h1>
          <p className="text-xs text-gray-500">NSE observed data · refreshed every minute{updated ? ` · updated ${updated} IST` : ''}</p>
        </header>
        {err && <p className="text-sm text-red-600">{err}</p>}
        {!data && !err && <p className="text-sm text-gray-500">Loading…</p>}
        {data && (
          <>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <Panel title="Market breadth" note={b ? `As of ${b.date}` : 'Breadth is unavailable right now.'}>
                {b ? (
                  <div className="space-y-2 text-xs">
                    <div className="flex h-3 w-full overflow-hidden rounded bg-gray-200 dark:bg-gray-800">
                      <div className="bg-green-500" style={{ width: `${advShare}%` }} />
                      <div className="bg-red-500" style={{ width: `${100 - advShare}%` }} />
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <div>Advancing <b className="text-green-700">{b.advances}</b></div>
                      <div>Declining <b className="text-red-700">{b.declines}</b></div>
                      <div>Unchanged <b>{b.unchanged}</b></div>
                      <div>Advance/decline ratio <b>{b.ad_ratio ?? '—'}</b></div>
                      {data.vix && (
                        <div>
                          India VIX <b>{data.vix.last ?? '—'}</b>
                          {data.vix.pct_change !== null && (
                            <span className={data.vix.pct_change >= 0 ? 'text-red-700' : 'text-green-700'}> ({pct(data.vix.pct_change)})</span>
                          )}
                        </div>
                      )}
                    </div>
                  </div>
                ) : <p className="text-xs text-gray-500">No breadth data.</p>}
              </Panel>
              <Panel title="Market regime" note="Rule-based, from Nifty, Bank Nifty and India VIX (observed).">
                {regime ? (
                  <div className="space-y-1 text-xs">
                    <div>Trend <b>{regime.trend.replace(/_/g, ' ')}</b> · Volatility <b>{regime.volatility.replace(/_/g, ' ')}</b> · Confidence <b>{regime.confidence}</b></div>
                    <div className="text-gray-500">{regime.volatility_note}</div>
                  </div>
                ) : <p className="text-xs text-gray-500">No regime classified yet.</p>}
              </Panel>
            </div>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <Panel title="Strongest indices (sectors and benchmarks)" note="Largest gains today.">
                {data.top_indices.length ? <MoveTable rows={data.top_indices} /> : <p className="text-xs text-gray-500">Unavailable.</p>}
              </Panel>
              <Panel title="Weakest indices" note="Largest falls today.">
                {data.bottom_indices.length ? <MoveTable rows={[...data.bottom_indices].reverse()} /> : <p className="text-xs text-gray-500">Unavailable.</p>}
              </Panel>
            </div>
            <Panel title="Live movers (NIFTY 50)" note="Top stocks by daily move, from NSE's live gainers and losers.">
              {data.movers.length ? (
                <table className="w-full text-left text-xs">
                  <thead className="text-gray-500"><tr><th className="p-1">Symbol</th><th className="p-1">Move</th><th className="p-1">Last price</th></tr></thead>
                  <tbody>
                    {data.movers.map(m => (
                      <tr key={m.symbol} className="border-t border-gray-100 dark:border-gray-800">
                        <td className="p-1 font-medium">{m.symbol}</td>
                        <td className={`p-1 ${m.move_pct >= 0 ? 'text-green-700' : 'text-red-700'}`}>{pct(m.move_pct)}</td>
                        <td className="p-1">{m.ltp ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : <p className="text-xs text-gray-500">Movers are unavailable right now.</p>}
            </Panel>
            <p className="text-xs text-gray-400">{data.note}</p>
          </>
        )}
      </main>
    </div>
  )
}
