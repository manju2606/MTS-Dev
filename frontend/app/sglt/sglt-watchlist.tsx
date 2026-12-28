'use client'

// Live watchlist for the SGLT view: quotes, OHLC, 52-week range, trend,
// RSI and AI score for every symbol in the user's watchlist.
// Quotes refresh every 10 seconds. Read-only: it places no orders.

import Link from 'next/link'
import { useCallback, useEffect, useState } from 'react'
import { addItemToWatchlist, analyzeBatch, getWatchlistQuotes, removeItemFromWatchlist } from '@/lib/api'
import type { AIRecommendation, StockScore, WatchlistQuote } from '@/lib/api'

const LIVE_MS = 10_000
const MAX_SCORE_BATCH = 10

const num = (n: number | null | undefined, d = 2) =>
  n == null || Number.isNaN(n) ? '—' : n.toLocaleString('en-IN', { minimumFractionDigits: d, maximumFractionDigits: d })

const signed = (n: number | null | undefined, d = 2) =>
  n == null || Number.isNaN(n) ? '—' : `${n >= 0 ? '+' : ''}${n.toFixed(d)}`

const tone = (n: number | null | undefined) =>
  n == null ? 'text-zinc-500' : n >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-500 dark:text-red-400'

// Compact Indian volume units: Cr / L / plain.
function compactVol(n: number | null | undefined): string {
  if (n == null || Number.isNaN(n)) return '—'
  if (n >= 1e7) return `${(n / 1e7).toFixed(2)} Cr`
  if (n >= 1e5) return `${(n / 1e5).toFixed(2)} L`
  return n.toLocaleString('en-IN')
}

const TREND_STYLE: Record<string, string> = {
  BULLISH: 'text-emerald-600 dark:text-emerald-400',
  BEARISH: 'text-red-500 dark:text-red-400',
  MIXED:   'text-amber-600 dark:text-amber-400',
}

const SIGNAL_STYLE: Record<string, string> = {
  BUY:  'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/60 dark:text-emerald-300',
  SELL: 'bg-red-100 text-red-800 dark:bg-red-900/60 dark:text-red-300',
  HOLD: 'bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300',
}

type Score = { value: number; label: string; source: 'Pick' | 'AI' }

export function SgltWatchlist({ token, wlId, version, picks, onChanged }: {
  token: string
  wlId: string
  version: number
  picks: StockScore[]
  onChanged: () => void
}) {
  const [quotes, setQuotes] = useState<WatchlistQuote[]>([])
  const [err, setErr] = useState<string | null>(null)
  const [updated, setUpdated] = useState<Date | null>(null)
  const [ai, setAi] = useState<Record<string, AIRecommendation>>({})
  const [scoring, setScoring] = useState(false)
  const [newSymbol, setNewSymbol] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    if (!token || !wlId) return
    try {
      setQuotes(await getWatchlistQuotes(token, wlId))
      setUpdated(new Date())
      setErr(null)
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Could not load quotes')
    }
  }, [token, wlId])

  // Live refresh: load now, then every 10 seconds. `version` forces a reload after add/remove.
  useEffect(() => {
    load()
    const id = setInterval(load, LIVE_MS)
    return () => clearInterval(id)
  }, [load, version])

  const pickMap = new Map(picks.map(p => [p.symbol, p]))

  function scoreFor(sym: string): Score | null {
    const p = pickMap.get(sym)
    if (p) return { value: p.score, label: p.signal.replace('_', ' '), source: 'Pick' }
    const r = ai[sym]
    if (r) return { value: Math.round(r.confidence * 100), label: r.signal, source: 'AI' }
    return null
  }

  async function scoreUnscored() {
    const missing = quotes
      .map(q => q.symbol)
      .filter(s => !pickMap.has(s) && !ai[s])
      .slice(0, MAX_SCORE_BATCH)
    if (missing.length === 0) return
    setScoring(true)
    try {
      const res = await analyzeBatch(token, missing)
      setAi(prev => ({ ...prev, ...Object.fromEntries(res.map(r => [r.symbol, r])) }))
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'AI scoring failed')
    } finally {
      setScoring(false)
    }
  }

  async function addSymbol(e: React.FormEvent) {
    e.preventDefault()
    const sym = newSymbol.trim().toUpperCase()
    if (!sym) return
    setBusy(true)
    try {
      await addItemToWatchlist(token, wlId, sym)
      setNewSymbol('')
      onChanged()
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : 'Could not add symbol')
    } finally {
      setBusy(false)
    }
  }

  async function removeSymbol(sym: string) {
    try {
      await removeItemFromWatchlist(token, wlId, sym)
      onChanged()
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Could not remove symbol')
    }
  }

  const unscoredCount = quotes.filter(q => !pickMap.has(q.symbol) && !ai[q.symbol]).length

  return (
    <section className="rounded-xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <h2 className="text-sm font-semibold text-zinc-900 dark:text-zinc-50">Watchlist</h2>
          <span className="flex items-center gap-1 text-[11px] text-emerald-600 dark:text-emerald-400">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" /> Live · 10s
          </span>
          <span className="text-[11px] text-zinc-400">
            {quotes.length} symbols{updated ? ` · ${updated.toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour12: false })}` : ''}
          </span>
        </div>
        <div className="flex items-center gap-2">
          {unscoredCount > 0 && (
            <button onClick={scoreUnscored} disabled={scoring}
              className="rounded-md bg-zinc-100 px-2.5 py-1 text-[11px] font-semibold text-zinc-700 hover:bg-zinc-200 disabled:opacity-50 dark:bg-zinc-800 dark:text-zinc-200">
              {scoring ? 'Scoring…' : `AI score ${Math.min(unscoredCount, MAX_SCORE_BATCH)}`}
            </button>
          )}
          <form onSubmit={addSymbol} className="flex gap-1.5">
            <input value={newSymbol} onChange={e => setNewSymbol(e.target.value)} placeholder="Add symbol"
              className="w-32 rounded-lg border border-zinc-300 bg-white px-2 py-1 text-xs dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-100" />
            <button type="submit" disabled={busy}
              className="rounded-lg bg-zinc-900 px-2.5 py-1 text-xs font-semibold text-white disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900">Add</button>
          </form>
        </div>
      </div>

      {err && <p className="mb-2 text-xs text-red-500">{err}</p>}

      {quotes.length === 0 ? (
        <p className="py-6 text-center text-xs text-zinc-400">{wlId ? 'Loading watchlist…' : 'No watchlist yet.'}</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full whitespace-nowrap text-xs">
            <thead>
              <tr className="border-b border-zinc-100 text-left text-zinc-400 dark:border-zinc-800">
                <th className="py-2 pr-3 font-medium">Symbol</th>
                <th className="py-2 pr-3 font-medium">Sector</th>
                <th className="py-2 pr-3 text-right font-medium">LTP</th>
                <th className="py-2 pr-3 text-right font-medium">Chg ₹</th>
                <th className="py-2 pr-3 text-right font-medium">Chg %</th>
                <th className="py-2 pr-3 text-right font-medium">Open</th>
                <th className="py-2 pr-3 text-right font-medium">High</th>
                <th className="py-2 pr-3 text-right font-medium">Low</th>
                <th className="py-2 pr-3 text-right font-medium">Prev close</th>
                <th className="py-2 pr-3 text-right font-medium">VWAP</th>
                <th className="py-2 pr-3 text-right font-medium">ATP</th>
                <th className="py-2 pr-3 text-right font-medium">Volume</th>
                <th className="py-2 pr-3 text-right font-medium">Vol ×avg</th>
                <th className="py-2 pr-3 text-right font-medium">52W H</th>
                <th className="py-2 pr-3 text-right font-medium">52W L</th>
                <th className="py-2 pr-3 text-right font-medium">% from H</th>
                <th className="py-2 pr-3 text-right font-medium">% from L</th>
                <th className="py-2 pr-3 font-medium">Trend</th>
                <th className="py-2 pr-3 text-right font-medium">RSI</th>
                <th className="py-2 pr-3 font-medium">AI score</th>
                <th className="py-2 text-right font-medium">Actions</th>
              </tr>
            </thead>
            <tbody>
              {quotes.map(q => {
                const s = scoreFor(q.symbol)
                const rec = ai[q.symbol]
                return (
                  <tr key={q.symbol} className="border-b border-zinc-50 dark:border-zinc-800/60">
                    <td className="py-2 pr-3">
                      <p className="font-semibold text-zinc-900 dark:text-zinc-50">{q.display_symbol || q.symbol}</p>
                      <p className="max-w-[180px] truncate text-[10px] text-zinc-400">{q.company_name}</p>
                      {q.error && <p className="text-[10px] text-red-500">{q.error}</p>}
                    </td>
                    <td className="py-2 pr-3 text-zinc-500">{q.sector || '—'}</td>
                    <td className="py-2 pr-3 text-right text-sm font-bold tabular-nums text-zinc-900 dark:text-zinc-50">{num(q.ltp)}</td>
                    <td className={`py-2 pr-3 text-right tabular-nums ${tone(q.change)}`}>{signed(q.change)}</td>
                    <td className={`py-2 pr-3 text-right tabular-nums font-semibold ${tone(q.change_pct)}`}>{signed(q.change_pct)}%</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{num(q.open)}</td>
                    <td className="py-2 pr-3 text-right tabular-nums text-emerald-600 dark:text-emerald-400">{num(q.day_high)}</td>
                    <td className="py-2 pr-3 text-right tabular-nums text-red-500">{num(q.day_low)}</td>
                    <td className="py-2 pr-3 text-right tabular-nums text-zinc-500">{num(q.prev_close)}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{num(q.vwap)}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{num(q.atp)}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{compactVol(q.volume)}</td>
                    <td className={`py-2 pr-3 text-right tabular-nums ${q.vol_ratio >= 1.5 ? 'font-semibold text-emerald-600 dark:text-emerald-400' : 'text-zinc-500'}`}>
                      {q.vol_ratio != null ? `${q.vol_ratio.toFixed(2)}×` : '—'}
                    </td>
                    <td className="py-2 pr-3 text-right tabular-nums text-zinc-500">{num(q.week52_high)}</td>
                    <td className="py-2 pr-3 text-right tabular-nums text-zinc-500">{num(q.week52_low)}</td>
                    <td className={`py-2 pr-3 text-right tabular-nums ${q.pct_from_52w_high >= -5 ? 'text-emerald-600 dark:text-emerald-400' : q.pct_from_52w_high >= -15 ? 'text-amber-500' : 'text-red-500'}`}>
                      {signed(q.pct_from_52w_high, 1)}%
                    </td>
                    <td className="py-2 pr-3 text-right tabular-nums text-zinc-500">{signed(q.pct_from_52w_low, 1)}%</td>
                    <td className={`py-2 pr-3 font-semibold ${TREND_STYLE[q.trend] ?? 'text-zinc-500'}`}>{q.trend ?? '—'}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{num(q.rsi, 1)}</td>
                    <td className="py-2 pr-3">
                      {s ? (
                        <div className="flex items-center gap-1.5">
                          <span className="font-bold tabular-nums text-zinc-900 dark:text-zinc-50">{s.value}</span>
                          <span className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${SIGNAL_STYLE[s.label] ?? 'bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300'}`}>{s.label}</span>
                          <span className="text-[9px] text-zinc-400">{s.source}</span>
                        </div>
                      ) : <span className="text-zinc-400">—</span>}
                      {rec && rec.explanation && (
                        <p className="max-w-[220px] truncate text-[10px] text-zinc-400" title={rec.explanation}>
                          SL {num(rec.stop_loss)} · T {num(rec.target)} · R:R {num(rec.risk_reward_ratio, 2)}
                        </p>
                      )}
                    </td>
                    <td className="py-2 text-right">
                      <Link href={`/trade?symbol=${encodeURIComponent(q.symbol)}`} className="mr-2 text-indigo-500 hover:text-indigo-700">Trade</Link>
                      <button onClick={() => removeSymbol(q.symbol)} className="text-zinc-400 hover:text-red-500">Remove</button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
