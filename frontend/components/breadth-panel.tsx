'use client'

import { useEffect, useMemo, useState } from 'react'
import { getBreadth, type BreadthSnapshot } from '@/lib/api'

type SortKey = 'sector' | 'rel_day_pct' | 'rel_week_pct' | 'rel_month_pct' | 'breadth_advancing_pct' | 'volume_ratio' | 'state'

const STATE_STYLE: Record<string, string> = {
  leading: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200',
  recovering: 'bg-sky-100 text-sky-800 dark:bg-sky-900 dark:text-sky-200',
  weakening: 'bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-200',
  deteriorating: 'bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200',
  insufficient_history: 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-300',
}
const DIVERGENCE_STYLE: Record<string, string> = {
  narrow_rally: 'border-amber-400 bg-amber-50 text-amber-900 dark:bg-amber-950 dark:text-amber-200',
  narrow_decline: 'border-sky-400 bg-sky-50 text-sky-900 dark:bg-sky-950 dark:text-sky-200',
  aligned: 'border-gray-200 bg-white text-gray-700 dark:bg-gray-900 dark:text-gray-300',
  unavailable: 'border-gray-200 bg-gray-50 text-gray-500 dark:bg-gray-900',
}
const fmtPct = (v: number | null | undefined, signed = false) =>
  v === null || v === undefined ? '—' : `${signed && v > 0 ? '+' : ''}${v.toFixed(2)}%`
const relCell = (v: number | null) => (
  <span className={v === null ? 'text-gray-400' : v >= 0 ? 'text-emerald-600' : 'text-red-600'}>{fmtPct(v, true)}</span>
)

export function BreadthPanel({ token }: { token: string }) {
  const [data, setData] = useState<BreadthSnapshot | null>(null)
  const [err, setErr] = useState('')
  const [sortKey, setSortKey] = useState<SortKey>('rel_week_pct')
  const [desc, setDesc] = useState(true)

  useEffect(() => {
    if (!token) return
    getBreadth(token).then(setData).catch(e => setErr(e instanceof Error ? e.message : 'Failed to load breadth'))
  }, [token])

  const sectors = useMemo(() => {
    if (!data) return []
    return [...data.sectors].sort((a, b) => {
      const av = a[sortKey] ?? -Infinity
      const bv = b[sortKey] ?? -Infinity
      const cmp = typeof av === 'string' || typeof bv === 'string' ? String(av).localeCompare(String(bv)) : (av as number) - (bv as number)
      return desc ? -cmp : cmp
    })
  }, [data, sortKey, desc])

  const header = (key: SortKey, label: string) => (
    <th className="cursor-pointer select-none p-1 hover:text-gray-900 dark:hover:text-gray-100"
      onClick={() => { if (sortKey === key) setDesc(!desc); else { setSortKey(key); setDesc(true) } }}>
      {label}{sortKey === key ? (desc ? ' ▼' : ' ▲') : ''}
    </th>
  )

  if (err) return <p className="text-sm text-red-600">{err}</p>
  if (!data) return <p className="text-sm text-gray-500">Loading breadth…</p>

  const mw = data.market_wide
  const ub = data.universe_breadth
  const vb = data.volume_breadth

  return (
    <div className="space-y-4">
      <div className={`rounded-lg border p-3 text-sm ${DIVERGENCE_STYLE[data.divergence.state] ?? DIVERGENCE_STYLE.aligned}`}>
        <b>Breadth check:</b> {data.divergence.message}
      </div>

      <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
        <h2 className="text-sm font-semibold">Market-wide breadth (NSE, live)</h2>
        {mw ? (
          <div className="mt-3 grid grid-cols-2 gap-2 text-xs md:grid-cols-4">
            <div>Advancing <b className="text-emerald-600">{mw.advancing}</b></div>
            <div>Declining <b className="text-red-600">{mw.declining}</b></div>
            <div>Unchanged <b>{mw.unchanged}</b></div>
            <div>Advance/decline <b>{mw.ad_ratio ?? '—'}</b></div>
            <div>52-week highs <b className="text-emerald-600">{mw.new_52w_highs}</b></div>
            <div>52-week lows <b className="text-red-600">{mw.new_52w_lows}</b></div>
            <div>{mw.benchmark_name ?? 'Benchmark'} <b>{fmtPct(mw.benchmark_pct, true)}</b></div>
          </div>
        ) : <p className="mt-2 text-xs text-gray-500">Market-wide breadth is unavailable right now.</p>}
      </section>

      <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
        <h2 className="text-sm font-semibold">Participation in the stock universe</h2>
        <p className="mt-1 text-xs text-gray-500">
          {data.universe.note} Based on {data.universe.stocks_with_history} stocks with stored daily history.
        </p>
        {ub.stocks > 0 ? (
          <div className="mt-3 grid grid-cols-2 gap-2 text-xs md:grid-cols-4">
            <div>Above 20-day EMA <b>{fmtPct(ub.pct_above_ema20)}</b></div>
            <div>Above 50-day EMA <b>{fmtPct(ub.pct_above_ema50)}</b></div>
            <div>Above 200-day EMA <b>{fmtPct(ub.pct_above_ema200)}</b></div>
            <div>Volume above 20-day avg <b>{fmtPct(vb.pct_volume_above_20d_avg)}</b></div>
            <div>Heavy-volume stocks rising <b>{fmtPct(vb.pct_heavy_volume_advancing)}</b></div>
            <div>New 52-week highs (sample) <b>{ub.new_highs}</b></div>
            <div>New 52-week lows (sample) <b>{ub.new_lows}</b></div>
          </div>
        ) : <p className="mt-2 text-xs text-gray-500">No stock history is stored yet.</p>}
      </section>

      <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
        <h2 className="text-sm font-semibold">Sector rotation</h2>
        <p className="mt-1 text-xs text-gray-500">
          Relative to Nifty over the day, week and month. Leading: up on day and week. Recovering: up today, down over the week.
          Weakening: down today, up over the week. Deteriorating: down on both. Click a column to sort.
        </p>
        {sectors.length === 0 ? (
          <p className="mt-3 text-xs text-gray-500">Sector rotation needs Nifty history and stored stock history.</p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-gray-500">
                <tr>
                  {header('sector', 'Sector')}
                  {header('rel_day_pct', 'Day vs Nifty')}
                  {header('rel_week_pct', 'Week vs Nifty')}
                  {header('rel_month_pct', 'Month vs Nifty')}
                  {header('breadth_advancing_pct', 'Stocks rising')}
                  {header('volume_ratio', 'Volume vs avg')}
                  {header('state', 'State')}
                </tr>
              </thead>
              <tbody>
                {sectors.map(s => (
                  <tr key={s.sector} className="border-t border-gray-100 dark:border-gray-800">
                    <td className="p-1 font-medium">{s.sector} <span className="text-gray-400">({s.stocks})</span></td>
                    <td className="p-1">{relCell(s.rel_day_pct)}</td>
                    <td className="p-1">{relCell(s.rel_week_pct)}</td>
                    <td className="p-1">{relCell(s.rel_month_pct)}</td>
                    <td className="p-1">{fmtPct(s.breadth_advancing_pct)}</td>
                    <td className="p-1">{s.volume_ratio === null ? '—' : `${s.volume_ratio.toFixed(2)}×`}</td>
                    <td className="p-1">
                      <span className={`rounded px-2 py-0.5 ${STATE_STYLE[s.state] ?? STATE_STYLE.insufficient_history}`}>
                        {s.state.replace('_', ' ')}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {!data.sources.index_history && (
          <p className="mt-2 text-xs text-amber-700">Nifty history is unavailable, so sector rotation is not shown.</p>
        )}
      </section>
    </div>
  )
}
