'use client'

import { useEffect, useState } from 'react'
import { getIntradayIntel, type IntradayIntel, type IntradayStat } from '@/lib/api'

const pctText = (v: number) => `${v.toFixed(1)}%`
const r = (v: number) => `${v >= 0 ? '+' : ''}${v.toFixed(3)}R`

function StatRow({ label, s }: { label: string; s: IntradayStat }) {
  return (
    <tr className="border-t border-gray-100 dark:border-gray-800">
      <td className="p-1">{label}</td>
      <td className="p-1">{s.trades}</td>
      <td className="p-1">{pctText(s.hit_rate_pct)} <span className="text-gray-500">({s.hit_rate_ci95_pct[0]}–{s.hit_rate_ci95_pct[1]})</span></td>
      <td className="p-1">{r(s.expectancy_r)} <span className="text-gray-500">({r(s.expectancy_ci95_r[0])} to {r(s.expectancy_ci95_r[1])})</span></td>
      <td className="p-1">{s.enough_sample ? 'yes' : 'no, under 30'}</td>
    </tr>
  )
}

export function IntradayIntelPanel({ token }: { token: string }) {
  const [data, setData] = useState<IntradayIntel | null>(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    if (!token) return
    getIntradayIntel(token)
      .then(setData)
      .catch(e => setErr(e instanceof Error ? e.message : 'Failed to load intraday data'))
  }, [token])

  const v = data?.validation

  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200">
        {data?.status ?? 'Checking validation…'}
      </div>
      {err && <p className="text-sm text-red-600">{err}</p>}

      {v && (
        <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
          <h2 className="text-sm font-semibold">Replay validation, out of sample</h2>
          <p className="mt-1 text-xs text-gray-500">{v.method}</p>
          <p className="mt-2 text-xs"><b>Verdict:</b> {v.verdict}</p>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-gray-500">
                <tr><th className="p-1">Entry window (IST)</th><th className="p-1">Trades</th><th className="p-1">Win rate (95% CI)</th><th className="p-1">Expectancy (95% CI)</th><th className="p-1">Enough sample</th></tr>
              </thead>
              <tbody>
                <StatRow label="All day" s={v.baseline.out_of_sample.overall} />
                {Object.entries(v.session_windows_out_of_sample).map(([w, x]) =>
                  x.overall.trades > 0 ? <StatRow key={w} label={w} s={x.overall} /> : (
                    <tr key={w} className="border-t border-gray-100 dark:border-gray-800"><td className="p-1">{w}</td><td className="p-1" colSpan={4}>No trades</td></tr>
                  ),
                )}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-xs text-gray-500">Selection {v.selection_period.join(' to ')} · test {v.test_period.join(' to ')} · {v.symbols_fetched} names, {v.days} days</p>
        </section>
      )}

      {data && (
        <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
          <h2 className="text-sm font-semibold">Intraday paper orders, {data.date}</h2>
          {data.orders_today.length === 0 ? (
            <p className="mt-3 text-xs text-gray-500">No intraday orders today.</p>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-gray-500">
                  <tr><th className="p-1">Time</th><th className="p-1">Symbol</th><th className="p-1">Side</th><th className="p-1">Strategy</th><th className="p-1">Requested</th><th className="p-1">Executed</th><th className="p-1">Qty</th><th className="p-1">Status</th><th className="p-1">Note</th></tr>
                </thead>
                <tbody>
                  {data.orders_today.map((o, i) => (
                    <tr key={`${o.symbol}-${o.time}-${i}`} className="border-t border-gray-100 dark:border-gray-800">
                      <td className="p-1">{o.time.replace('T', ' ')}</td>
                      <td className="p-1 font-medium">{o.symbol}</td>
                      <td className={`p-1 ${o.side === 'BUY' ? 'text-green-700' : 'text-red-700'}`}>{o.side}</td>
                      <td className="p-1">{o.strategy}</td>
                      <td className="p-1">{o.requested_price ?? '—'}</td>
                      <td className="p-1">{o.executed_price ?? '—'}</td>
                      <td className="p-1">{o.filled_quantity}/{o.quantity}</td>
                      <td className="p-1">{o.status}</td>
                      <td className="p-1 text-gray-500">{o.reason ?? ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="mt-3 text-xs text-gray-400">{data.note}</p>
        </section>
      )}
    </div>
  )
}
