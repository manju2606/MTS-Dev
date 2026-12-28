'use client'

import { useEffect, useState } from 'react'
import { getExecutionQuality, type ExecutionQuality } from '@/lib/api'

const PERIODS = [{ key: 'day', label: 'Day' }, { key: 'week', label: 'Week' }, { key: 'month', label: 'Month' }, { key: 'year', label: 'Year' }] as const
const bps = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(2)} bps`)
const pct = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${v.toFixed(1)}%`)

export function ExecutionQualityPanel({ token }: { token: string }) {
  const [period, setPeriod] = useState<(typeof PERIODS)[number]['key']>('week')
  const [data, setData] = useState<ExecutionQuality | null>(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    if (!token) return
    getExecutionQuality(token, period)
      .then(d => { setData(d); setErr('') })
      .catch(e => setErr(e instanceof Error ? e.message : 'Failed to load execution quality'))
  }, [token, period])

  const btn = (on: boolean) =>
    `rounded px-2 py-1 text-xs ${on ? 'bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900' : 'border border-zinc-300 dark:border-zinc-700'}`

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-zinc-500">Simulated fills. Slippage is the fill against the signal price; positive means a worse fill.</p>
        <div className="flex gap-1">
          {PERIODS.map(p => <button key={p.key} className={btn(period === p.key)} onClick={() => setPeriod(p.key)}>{p.label}</button>)}
        </div>
      </div>
      {err && <p className="text-sm text-red-600">{err}</p>}
      {!data && !err && <p className="text-sm text-zinc-500">Loading…</p>}
      {data && (
        <>
          <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
            <div className="rounded-lg border border-zinc-200 p-3 text-xs dark:border-zinc-800">Orders <b className="block text-base">{data.overall.orders}</b></div>
            <div className="rounded-lg border border-zinc-200 p-3 text-xs dark:border-zinc-800">Fill rate <b className="block text-base">{pct(data.overall.fill_rate_pct)}</b></div>
            <div className="rounded-lg border border-zinc-200 p-3 text-xs dark:border-zinc-800">Mean slippage <b className="block text-base">{bps(data.overall.mean_slippage_bps)}</b></div>
            <div className="rounded-lg border border-zinc-200 p-3 text-xs dark:border-zinc-800">Fees, % of gross <b className="block text-base">{data.overall.fees_pct_of_gross === null ? '—' : `${data.overall.fees_pct_of_gross.toFixed(3)}%`}</b></div>
          </div>
          <p className="text-xs text-zinc-500">Reject rate {pct(data.overall.reject_rate_pct)} · partial fills {pct(data.overall.partial_fill_pct)} · p90 slippage {bps(data.overall.p90_abs_slippage_bps)} · worst {bps(data.overall.worst_slippage_bps)}</p>

          {Object.keys(data.by_strategy).length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-zinc-500">
                  <tr><th className="p-1">Strategy</th><th className="p-1">Orders</th><th className="p-1">Fill rate</th><th className="p-1">Reject rate</th><th className="p-1">Partial fills</th><th className="p-1">Mean slippage</th><th className="p-1">p90 slippage</th><th className="p-1">Fees, % gross</th></tr>
                </thead>
                <tbody>
                  {Object.entries(data.by_strategy).map(([s, b]) => (
                    <tr key={s} className="border-t border-zinc-100 dark:border-zinc-800">
                      <td className="p-1 font-medium">{s}</td><td className="p-1">{b.orders}</td><td className="p-1">{pct(b.fill_rate_pct)}</td>
                      <td className="p-1">{pct(b.reject_rate_pct)}</td><td className="p-1">{pct(b.partial_fill_pct)}</td>
                      <td className="p-1">{bps(b.mean_slippage_bps)}</td><td className="p-1">{bps(b.p90_abs_slippage_bps)}</td>
                      <td className="p-1">{b.fees_pct_of_gross === null ? '—' : `${b.fees_pct_of_gross.toFixed(3)}%`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <section className="rounded-xl border border-zinc-200 p-4 dark:border-zinc-800">
            <h2 className="text-sm font-semibold">Why orders were rejected</h2>
            {data.reject_reasons.length === 0 ? <p className="mt-2 text-xs text-zinc-500">No rejected orders in this period.</p> : (
              <table className="mt-2 w-full text-left text-xs">
                <tbody>{data.reject_reasons.map(r => <tr key={r.reason} className="border-t border-zinc-100 dark:border-zinc-800"><td className="p-1">{r.reason}</td><td className="p-1 text-right">{r.count}</td></tr>)}</tbody>
              </table>
            )}
          </section>
          <p className="text-xs text-zinc-400">{data.note}</p>
        </>
      )}
    </div>
  )
}
