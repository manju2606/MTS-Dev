'use client'

import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { NavBar } from '@/components/nav-bar'
import { getBtstCalls, getBtstIntel, type BtstCallHistory, type BtstIntel } from '@/lib/api'

const FACTOR_LABELS: Record<string, string> = {
  close_near_high: 'Close near day high',
  volume_expansion: 'Volume expansion',
  uptrend: 'Uptrend',
  rsi_healthy: 'RSI 50–70',
  not_extended: 'Not extended',
  gap_risk_contained: 'Gap risk ≤3%',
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

export default function BtstIntelView() {
  const router = useRouter()
  const [data, setData] = useState<BtstIntel | null>(null)
  const [err, setErr] = useState('')
  const [period, setPeriod] = useState<BtstCallHistory['period']>('day')
  const [history, setHistory] = useState<BtstCallHistory | null>(null)
  const [token, setToken] = useState('')

  useEffect(() => {
    const t = localStorage.getItem('mts_token')
    if (!t) { router.replace('/login'); return }
    setToken(t)
    getBtstIntel(t)
      .then(setData)
      .catch(e => setErr(e instanceof Error ? e.message : 'Failed to load BTST data'))
  }, [router])

  useEffect(() => {
    if (!token) return
    getBtstCalls(token, period).then(setHistory).catch(() => setHistory(null))
  }, [token, period])

  const v = data?.validation

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-950">
      <NavBar active="BTST Intelligence" />
      <main className="mx-auto max-w-6xl space-y-4 p-4">
        <header>
          <h1 className="text-lg font-semibold">BTST intelligence</h1>
          <p className="text-xs text-gray-500">Buy today, sell tomorrow. Evidence page: nothing here changes trading.</p>
        </header>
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
                const g = v.gates.btst[period]
                const c = v.controls_same_rules_no_gate.btst[period]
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
            <h2 className="text-sm font-semibold">Eligible calls</h2>
            <p className="mt-1 text-xs text-gray-500">
              Call price is the close at the scan. Expected price is the target (2 ATR above the call). Stop is 1 ATR below. Target in days: 1 (next session).
            </p>
            {data.calls.length === 0 ? (
              <p className="mt-3 text-xs text-gray-500">No eligible BTST calls in the latest scan.</p>
            ) : (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-gray-500">
                    <tr>
                      <th className="p-1">Symbol</th>
                      <th className="p-1">LTP</th>
                      <th className="p-1">Call price</th>
                      <th className="p-1">Stop</th>
                      <th className="p-1">Expected price</th>
                      <th className="p-1">% target</th>
                      <th className="p-1">Target (days)</th>
                      <th className="p-1">Score</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.calls.map(c => (
                      <tr key={c.symbol} className="border-t border-gray-100 dark:border-gray-800">
                        <td className="p-1 font-medium">{c.symbol}</td>
                        <td className="p-1">
                          {c.ltp ?? '—'}
                          {c.ltp_change_pct !== null && (
                            <span className={c.ltp_change_pct >= 0 ? ' text-green-700' : ' text-red-700'}> ({pct(c.ltp_change_pct)})</span>
                          )}
                        </td>
                        <td className="p-1">{c.call_price ?? '—'}</td>
                        <td className="p-1">{c.stop ?? '—'}</td>
                        <td className="p-1">{c.expected_price ?? '—'}</td>
                        <td className="p-1">{c.target_pct !== null ? pct(c.target_pct) : '—'}</td>
                        <td className="p-1">{c.target_days}</td>
                        <td className="p-1">{c.score}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}

        {data && (
          <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold">Call history</h2>
              <div className="flex gap-1">
                {(['day', 'week', 'month', 'year'] as const).map(p => (
                  <button
                    key={p}
                    onClick={() => setPeriod(p)}
                    className={`rounded px-2 py-1 text-xs capitalize ${period === p ? 'bg-gray-900 text-white dark:bg-gray-100 dark:text-gray-900' : 'border border-gray-300 dark:border-gray-700'}`}
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
            {history && (
              <>
                <p className="mt-2 text-xs text-gray-500">
                  {history.from} to {history.to} · {history.summary.calls} calls · {history.summary.open} open ·
                  {' '}target {history.summary.target} · stop {history.summary.stop} · time {history.summary.time} ·
                  {' '}win rate {history.summary.win_rate_pct ?? '—'}% · average return {history.summary.avg_return_pct !== null ? pct(history.summary.avg_return_pct) : '—'}
                </p>
                {history.calls.length === 0 ? (
                  <p className="mt-3 text-xs text-gray-500">No calls in this period.</p>
                ) : (
                  <div className="mt-3 overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="text-gray-500">
                        <tr>
                          <th className="p-1">Call date</th>
                          <th className="p-1">Symbol</th>
                          <th className="p-1">Call price</th>
                          <th className="p-1">Stop</th>
                          <th className="p-1">Target</th>
                          <th className="p-1">Status</th>
                          <th className="p-1">Exit</th>
                          <th className="p-1">Return</th>
                        </tr>
                      </thead>
                      <tbody>
                        {history.calls.map(c => (
                          <tr key={`${c.symbol}-${c.call_date}`} className="border-t border-gray-100 dark:border-gray-800">
                            <td className="p-1">{c.call_date}</td>
                            <td className="p-1 font-medium">{c.symbol}</td>
                            <td className="p-1">{c.call_price}</td>
                            <td className="p-1">{c.stop}</td>
                            <td className="p-1">{c.target}</td>
                            <td className="p-1">{c.status}</td>
                            <td className="p-1">{c.exit_price !== null ? `${c.exit_price} (${c.exit_date})` : '—'}</td>
                            <td className={`p-1 ${c.return_pct !== null && c.return_pct < 0 ? 'text-red-700' : c.return_pct !== null ? 'text-green-700' : ''}`}>
                              {c.return_pct !== null ? pct(c.return_pct) : '—'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            )}
          </section>
        )}

        {data && (
          <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
            <h2 className="text-sm font-semibold">All BTST candidates from the scan</h2>
            <p className="mt-1 text-xs text-gray-500">Levels are shown for every candidate. Eligible means the score passes the gate.</p>
            <p className="mt-1 text-xs text-gray-500">
              {data.scan_started_at ? `From the scan at ${new Date(data.scan_started_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })} IST` : 'No successful scan yet.'}
              {data.candidates_truncated ? ` · showing the first ${data.candidates.length}` : ''}
            </p>
            {data.candidates.length === 0 ? (
              <p className="mt-3 text-xs text-gray-500">No BTST candidates in the latest scan.</p>
            ) : (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-gray-500">
                    <tr>
                      <th className="p-1">Symbol</th>
                      <th className="p-1">Score</th>
                      <th className="p-1">Eligible</th>
                      <th className="p-1">Call price</th>
                      <th className="p-1">Stop</th>
                      <th className="p-1">Target</th>
                      <th className="p-1">% target</th>
                      <th className="p-1">Factors met</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.candidates.map(c => (
                      <tr key={c.symbol} className="border-t border-gray-100 align-top dark:border-gray-800">
                        <td className="p-1 font-medium">{c.symbol}</td>
                        <td className="p-1">{c.score ?? '—'}</td>
                        <td className="p-1">{c.status !== 'ok' ? c.status : c.eligible ? 'yes' : 'no'}</td>
                        <td className="p-1">{c.levels.call_price ?? '—'}</td>
                        <td className="p-1">{c.levels.stop ?? '—'}</td>
                        <td className="p-1">{c.levels.expected_price ?? '—'}</td>
                        <td className="p-1">{c.levels.target_pct !== null ? pct(c.levels.target_pct) : '—'}</td>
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
      </main>
    </div>
  )
}
