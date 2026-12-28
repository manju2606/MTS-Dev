'use client'

import { useEffect, useState } from 'react'
import { getCallTracker, type CallTracker } from '@/lib/api'

const HORIZONS = [
  { key: 'all', label: 'All' }, { key: 'btst', label: 'BTST' }, { key: 'swing', label: 'Swing' }, { key: 'intraday', label: 'Intraday' },
] as const
const PERIODS = [{ key: 'day', label: 'Day' }, { key: 'week', label: 'Week' }, { key: 'month', label: 'Month' }, { key: 'year', label: 'Year' }] as const
const HORIZON_NAME: Record<string, string> = { btst: 'BTST', swing: 'Swing', intraday: 'Intraday' }
const pct = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(2)}%`)
const num = (v: number | null | undefined) => (v === null || v === undefined ? '—' : v.toFixed(2))

export function CallTrackerPanel({ token }: { token: string }) {
  const [horizon, setHorizon] = useState<(typeof HORIZONS)[number]['key']>('all')
  const [period, setPeriod] = useState<(typeof PERIODS)[number]['key']>('week')
  const [data, setData] = useState<CallTracker | null>(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    if (!token) return
    getCallTracker(token, period, horizon)
      .then(d => { setData(d); setErr('') })
      .catch(e => setErr(e instanceof Error ? e.message : 'Failed to load the call tracker'))
  }, [token, period, horizon])

  const btn = (on: boolean) =>
    `rounded px-2 py-1 text-xs ${on ? 'bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900' : 'border border-zinc-300 dark:border-zinc-700'}`

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex gap-1">
          {HORIZONS.map(h => <button key={h.key} className={btn(horizon === h.key)} onClick={() => setHorizon(h.key)}>{h.label}</button>)}
        </div>
        <div className="flex gap-1">
          {PERIODS.map(p => <button key={p.key} className={btn(period === p.key)} onClick={() => setPeriod(p.key)}>{p.label}</button>)}
        </div>
      </div>
      {err && <p className="text-sm text-red-600">{err}</p>}
      {!data && !err && <p className="text-sm text-gray-500">Loading calls…</p>}
      {data && (
        <>
          <p className="text-xs text-gray-500">{data.from} to {data.to}</p>
          <div className="grid grid-cols-1 gap-2 md:grid-cols-3">
            {Object.keys(data.summary).length === 0 && <p className="text-xs text-gray-500">No calls in this period.</p>}
            {Object.entries(data.summary).map(([h, s]) => (
              <div key={h} className="rounded-lg border border-gray-200 p-3 text-xs dark:border-gray-800">
                <div className="font-semibold">{HORIZON_NAME[h] ?? h}</div>
                <div>{s.calls} calls · <b>{s.open}</b> open · <b>{s.closed}</b> closed</div>
                <div>Target {s.target} · Stop {s.stop} · Time {s.time}</div>
                <div>Win rate {s.win_rate_pct === null ? '—' : `${s.win_rate_pct}%`} · Avg return {pct(s.avg_return_pct)}</div>
              </div>
            ))}
          </div>
          {data.calls.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-zinc-500">
                  <tr>
                    <th className="p-1">Call date</th><th className="p-1">Horizon</th><th className="p-1">Symbol</th>
                    <th className="p-1">Call price</th><th className="p-1">Stop</th><th className="p-1">Target date</th>
                    <th className="p-1">Target price</th><th className="p-1">Target %</th><th className="p-1">Status</th>
                    <th className="p-1">Result</th><th className="p-1">Exit</th><th className="p-1">Return</th>
                    <th className="p-1">Traded</th>
                  </tr>
                </thead>
                <tbody>
                  {data.calls.map((c, i) => (
                    <tr key={`${c.horizon}-${c.symbol}-${c.call_date}-${i}`} className="border-t border-zinc-100 dark:border-zinc-800">
                      <td className="p-1">{c.call_date}</td>
                      <td className="p-1">{HORIZON_NAME[c.horizon] ?? c.horizon}</td>
                      <td className="p-1 font-medium">{c.symbol}</td>
                      <td className="p-1">{num(c.call_price)}</td>
                      <td className="p-1">{num(c.stop)}</td>
                      <td className="p-1">{c.target_date ?? '—'}</td>
                      <td className="p-1">{num(c.target)}</td>
                      <td className="p-1">{pct(c.target_pct)}</td>
                      <td className="p-1">
                        <span className={`rounded px-2 py-0.5 ${c.state === 'OPEN' ? 'bg-sky-100 text-sky-800 dark:bg-sky-900 dark:text-sky-200' : 'bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-200'}`}>
                          {c.state === 'OPEN' ? 'Open' : 'Closed'}
                        </span>
                      </td>
                      <td className="p-1">{c.result ?? '—'}</td>
                      <td className="p-1">{c.exit_price !== null ? `${num(c.exit_price)}${c.exit_date ? ` (${c.exit_date})` : ''}` : '—'}</td>
                      <td className={`p-1 ${c.return_pct !== null && c.return_pct < 0 ? 'text-red-600' : c.return_pct !== null ? 'text-emerald-600' : ''}`}>{pct(c.return_pct)}</td>
                      <td className="p-1">
                        {c.traded ? <span className="text-emerald-700">Yes{c.traded_date ? ` · ${c.traded_date}` : ''}</span> : <span className="text-zinc-400">Not traded</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  )
}
