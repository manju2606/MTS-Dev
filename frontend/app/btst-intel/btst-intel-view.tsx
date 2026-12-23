'use client'

import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { NavBar } from '@/components/nav-bar'
import { getBtstIntel, type BtstIntel } from '@/lib/api'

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

  useEffect(() => {
    const t = localStorage.getItem('mts_token')
    if (!t) { router.replace('/login'); return }
    getBtstIntel(t)
      .then(setData)
      .catch(e => setErr(e instanceof Error ? e.message : 'Failed to load BTST data'))
  }, [router])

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
            <h2 className="text-sm font-semibold">Today&apos;s BTST candidates</h2>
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
                      <th className="p-1">Close</th>
                      <th className="p-1">Factors met</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.candidates.map(c => (
                      <tr key={c.symbol} className="border-t border-gray-100 align-top dark:border-gray-800">
                        <td className="p-1 font-medium">{c.symbol}</td>
                        <td className="p-1">{c.score ?? '—'}</td>
                        <td className="p-1">{c.status !== 'ok' ? c.status : c.eligible ? 'yes' : 'no'}</td>
                        <td className="p-1">{c.evidence.close ?? '—'}</td>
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
