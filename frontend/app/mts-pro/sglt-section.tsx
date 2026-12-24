'use client'

import { useEffect, useState } from 'react'
import { getMtsProSglt, type SgltSnapshot } from '@/lib/api'

const pct = (v: number | null | undefined) => (v == null ? '—' : `${v >= 0 ? '+' : ''}${v.toFixed(2)}%`)

const triggerClass = (t: string) =>
  t === 'TOUCHED_TODAY'
    ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200'
    : t === 'NEAR'
      ? 'bg-amber-100 text-amber-800 dark:bg-amber-900 dark:text-amber-200'
      : 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-300'

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-gray-200 p-3 dark:border-gray-800">
      <div className="text-xs text-gray-500">{label}</div>
      <div className="text-base font-semibold">{value}</div>
    </div>
  )
}

export function SgltSection({ token }: { token: string }) {
  const [data, setData] = useState<SgltSnapshot | null>(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    if (!token) return
    getMtsProSglt(token).then(setData).catch(e => setErr(e instanceof Error ? e.message : 'Failed to load SGLT'))
  }, [token])

  return (
    <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold">SGLT: Stage-Gated Level Trading (paper only)</h2>
        {data?.built_at && <span className="text-xs text-gray-500">Built {data.built_at.replace('T', ' ')} IST</span>}
      </div>

      {err && <p className="mt-2 text-xs text-red-600">{err}</p>}
      {!err && !data && <p className="mt-2 text-xs text-gray-500">Loading…</p>}
      {data && data.status !== 'ready' && (
        <p className="mt-2 text-xs text-gray-500">{data.note ?? 'SGLT has not been built yet. It is rebuilt after the market close.'}</p>
      )}

      {data?.status === 'ready' && data.backtest && (
        <div className="mt-3 space-y-4">
          <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200">
            <div className="font-semibold">Default settings, chosen by the builder (not validated)</div>
            <ul className="mt-1 list-disc pl-5">
              <li>Reference price: the previous close. Level 1 is 5% below it, Level 2 is 10% below it.</li>
              <li>Trigger: a fresh touch of Level 1. Entry fills at Level 1; stop at Level 2.</li>
              <li>Gates: close above the 200-day average; RSI(14) at or below 40; Nifty above its 50-day average.</li>
              <li>Rule score = gates passed out of 3 × 100. Entry needs a score of at least 67 (two gates).</li>
              <li>Exits: half sold at the reference price, the rest at +5% above it, or after 10 trading days.</li>
              <li>The score is a rule count, not an AI model. Costs 0.20% round trip.</li>
            </ul>
          </div>

          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            <Stat label="Backtest trades (5 years)" value={String(data.backtest.summary.trades)} />
            <Stat label="Win rate" value={data.backtest.summary.win_rate_pct == null ? '—' : `${data.backtest.summary.win_rate_pct}%`} />
            <Stat label="Average return per trade" value={pct(data.backtest.summary.avg_return_pct)} />
            <Stat label="Total return (sum of trades)" value={pct(data.backtest.summary.total_return_pct)} />
            <Stat label="Profit factor" value={data.backtest.summary.profit_factor == null ? '—' : String(data.backtest.summary.profit_factor)} />
          </div>

          <div>
            <div className="mb-2 text-xs font-semibold text-gray-600 dark:text-gray-300">Current levels for the next session (latest close, all stocks)</div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-gray-500">
                  <tr>
                    <th className="p-1">Symbol</th><th className="p-1">Reference</th><th className="p-1">Level 1 (-5%)</th>
                    <th className="p-1">Level 2 (-10%)</th><th className="p-1">Distance to L1</th><th className="p-1">Trigger</th>
                    <th className="p-1">Rule score</th><th className="p-1">Entry gate</th>
                  </tr>
                </thead>
                <tbody>
                  {(data.scan ?? []).map(s => (
                    <tr key={s.symbol} className="border-t border-gray-100 dark:border-gray-800">
                      <td className="p-1 font-medium">{s.symbol}</td>
                      <td className="p-1">{s.reference}</td><td className="p-1">{s.level1}</td><td className="p-1">{s.level2}</td>
                      <td className="p-1">{s.distance_to_level1_pct.toFixed(2)}%</td>
                      <td className="p-1"><span className={`rounded px-2 py-0.5 ${triggerClass(s.trigger)}`}>{s.trigger.replace('_', ' ')}</span></td>
                      <td className="p-1">{s.score}</td>
                      <td className="p-1">{s.entry_gate}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div>
            <div className="mb-2 text-xs font-semibold text-gray-600 dark:text-gray-300">Backtest trades (latest 200)</div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-gray-500">
                  <tr>
                    <th className="p-1">Symbol</th><th className="p-1">Entry date</th><th className="p-1">Call price</th>
                    <th className="p-1">Exit date</th><th className="p-1">Exit price</th><th className="p-1">Reason</th>
                    <th className="p-1">Half sold early</th><th className="p-1">Days</th><th className="p-1">Return</th>
                  </tr>
                </thead>
                <tbody>
                  {data.backtest.trades.map((t, i) => (
                    <tr key={`${t.symbol}-${t.entry_date}-${i}`} className="border-t border-gray-100 dark:border-gray-800">
                      <td className="p-1 font-medium">{t.symbol}</td><td className="p-1">{t.entry_date}</td><td className="p-1">{t.entry}</td>
                      <td className="p-1">{t.exit_date}</td><td className="p-1">{t.exit}</td><td className="p-1">{t.reason}</td>
                      <td className="p-1">{t.partial_taken ? 'Yes' : 'No'}</td><td className="p-1">{t.days_held}</td>
                      <td className={`p-1 ${t.return_pct < 0 ? 'text-red-600' : 'text-emerald-600'}`}>{pct(t.return_pct)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          <div className="text-xs text-gray-500">{data.source}</div>
        </div>
      )}
    </section>
  )
}

