'use client'

import { useEffect, useState } from 'react'
import { getSwingIntel, type SwingIntel } from '@/lib/api'

const FACTOR_LABELS: Record<string, string> = {
  uptrend_ema50_above_ema200: 'Uptrend (EMA50 > EMA200)',
  pullback_near_ema20: 'Pullback near EMA20',
  trend_strength_adx: 'ADX ≥ 20',
  beats_index_20d: 'Beats index (20d)',
  volatility_in_band: 'ATR 1–4%',
  volume_trend_up: 'Volume trend up',
}

const pct = (v: number) => `${v >= 0 ? '+' : ''}${v.toFixed(1)}%`
const r = (v: number) => `${v >= 0 ? '+' : ''}${v.toFixed(3)}R`

function Stat({ label, value, ci }: { label: string; value: string; ci: string }) {
  return (
    <div className="rounded-lg border border-gray-200 p-3 dark:border-gray-800">
      <div className="text-xs text-gray-500">{label}</div>
      <div className="text-base font-semibold">{value}</div>
      <div className="text-xs text-gray-500">95% CI {ci}</div>
    </div>
  )
}

export function SwingIntelPanel({ token }: { token: string }) {
  const [data, setData] = useState<SwingIntel | null>(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    if (!token) return
    getSwingIntel(token)
      .then(setData)
      .catch(e => setErr(e instanceof Error ? e.message : 'Failed to load swing data'))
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
          <h2 className="text-sm font-semibold">Validation: gate against no-gate control</h2>
          <p className="mt-1 text-xs text-gray-500">{v.method}</p>
          <p className="mt-2 text-xs"><b>Verdict:</b> {v.verdict}</p>
          <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-2">
            {(['selection', 'out_of_sample'] as const).map(period => {
              const g = v.gates.swing[period]
              const c = v.controls_same_rules_no_gate.swing[period]
              return (
                <div key={period}>
                  <div className="mb-2 text-xs font-medium uppercase text-gray-500">{period.replace('_', ' ')}</div>
                  <div className="grid grid-cols-2 gap-2">
                    <Stat label={`Gate · ${g.trades} trades`} value={`${g.hit_rate_pct}% win`} ci={`${g.hit_rate_ci95_pct[0]}–${g.hit_rate_ci95_pct[1]}%`} />
                    <Stat label="Gate · expectancy" value={r(g.expectancy_r)} ci={`${r(g.expectancy_ci95_r[0])} to ${r(g.expectancy_ci95_r[1])}`} />
                    <Stat label={`Control · ${c.trades} trades`} value={`${c.hit_rate_pct}% win`} ci={`${c.hit_rate_ci95_pct[0]}–${c.hit_rate_ci95_pct[1]}%`} />
                    <Stat label="Control · expectancy" value={r(c.expectancy_r)} ci={`${r(c.expectancy_ci95_r[0])} to ${r(c.expectancy_ci95_r[1])}`} />
                  </div>
                </div>
              )
            })}
          </div>
          <p className="mt-3 text-xs text-gray-500">Period {v.period.join(' to ')} · out of sample from {v.out_of_sample_from}</p>
        </section>
      )}

      {data && (
        <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
          <h2 className="text-sm font-semibold">Swing candidates from the scan</h2>
          <p className="mt-1 text-xs text-gray-500">
            {data.scan_started_at ? `Scan at ${new Date(data.scan_started_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })} IST` : 'No successful scan yet.'}
            {data.candidates_truncated ? ` · showing the first ${data.candidates.length}` : ''}
          </p>
          {data.candidates.length === 0 ? (
            <p className="mt-3 text-xs text-gray-500">No swing candidates in the latest scan.</p>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-gray-500">
                  <tr>
                    <th className="p-1">Symbol</th><th className="p-1">Score</th><th className="p-1">Eligible</th>
                    <th className="p-1">Entry</th><th className="p-1">Stop</th><th className="p-1">Target</th>
                    <th className="p-1">% target</th><th className="p-1">Factors met</th>
                  </tr>
                </thead>
                <tbody>
                  {data.candidates.map(c => (
                    <tr key={c.symbol} className="border-t border-gray-100 align-top dark:border-gray-800">
                      <td className="p-1 font-medium">{c.symbol}</td>
                      <td className="p-1">{c.score ?? '—'}</td>
                      <td className="p-1">{c.status !== 'ok' ? c.status : c.eligible ? 'yes' : 'no'}</td>
                      <td className="p-1">{c.levels.entry ?? '—'}</td>
                      <td className="p-1">{c.levels.stop ?? '—'}</td>
                      <td className="p-1">{c.levels.target ?? '—'}</td>
                      <td className="p-1">
                        {c.levels.entry && c.levels.target ? pct((c.levels.target / c.levels.entry - 1) * 100) : '—'}
                      </td>
                      <td className="p-1">
                        {Object.entries(c.factors).map(([k, ok]) => (
                          <span key={k} className={`mr-2 inline-block ${ok ? 'text-green-700' : 'text-gray-400'}`}>
                            {ok ? '✓' : '✗'} {FACTOR_LABELS[k] ?? k}
                          </span>
                        ))}
                      </td>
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
