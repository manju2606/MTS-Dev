'use client'

import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { NavBar } from '@/components/nav-bar'
import { getMtsProLeaderboard, getMtsProTrades, type MtsProLeaderboard, type MtsProTrade } from '@/lib/api'

const money = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `₹${v.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`)
const pct = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${v.toFixed(1)}%`)

export default function MtsProView() {
  const router = useRouter()
  const [board, setBoard] = useState<MtsProLeaderboard | null>(null)
  const [trades, setTrades] = useState<MtsProTrade[]>([])
  const [err, setErr] = useState('')

  useEffect(() => {
    const t = localStorage.getItem('mts_token')
    if (!t) { router.replace('/login'); return }
    getMtsProLeaderboard(t).then(setBoard).catch(e => setErr(e instanceof Error ? e.message : 'Failed to load leaderboard'))
    getMtsProTrades(t).then(setTrades).catch(() => setTrades([]))
  }, [router])

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-950">
      <NavBar active="MTS PRO" />
      <main className="mx-auto max-w-6xl space-y-4 p-4">
        <header>
          <h1 className="text-lg font-semibold">MTS PRO</h1>
          <p className="text-xs text-gray-500">Six independent paper agents, each with its own portfolio. Research only: nothing here places a broker order.</p>
        </header>
        {err && <p className="text-sm text-red-600">{err}</p>}
        {board && (
          <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
            <h2 className="text-sm font-semibold">Leaderboard</h2>
            <p className="mt-1 text-xs text-gray-500">{board.ranking_note}</p>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-gray-500">
                  <tr>
                    <th className="p-1">Agent</th><th className="p-1">Capital</th><th className="p-1">Net P&amp;L</th><th className="p-1">Return</th>
                    <th className="p-1">Trades</th><th className="p-1">Win rate</th><th className="p-1">Profit factor</th>
                    <th className="p-1">Expectancy</th><th className="p-1">Max drawdown</th><th className="p-1">Open</th><th className="p-1">Sample</th>
                  </tr>
                </thead>
                <tbody>
                  {board.agents.map(a => (
                    <tr key={a.key} className="border-t border-gray-100 dark:border-gray-800">
                      <td className="p-1 font-medium">{a.name}</td>
                      <td className="p-1">{money(a.capital)}</td>
                      <td className={`p-1 ${a.net_pnl < 0 ? 'text-red-600' : 'text-emerald-600'}`}>{money(a.net_pnl)}</td>
                      <td className="p-1">{pct(a.net_return_pct)}</td>
                      <td className="p-1">{a.trades}</td>
                      <td className="p-1">{pct(a.win_rate_pct)}</td>
                      <td className="p-1">{a.profit_factor ?? '—'}</td>
                      <td className="p-1">{money(a.expectancy)}</td>
                      <td className="p-1">{money(a.max_drawdown)}</td>
                      <td className="p-1">{a.open_positions}</td>
                      <td className="p-1">{a.enough_sample ? 'enough' : 'too few trades'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}
        <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
          <h2 className="text-sm font-semibold">Recent trades</h2>
          {trades.length === 0 ? (
            <p className="mt-2 text-xs text-gray-500">No MTS PRO trades yet. The agents trade during market hours on fresh five-minute bars.</p>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-gray-500">
                  <tr><th className="p-1">Agent</th><th className="p-1">Symbol</th><th className="p-1">Side</th><th className="p-1">Entry time</th><th className="p-1">Entry</th><th className="p-1">Stop</th><th className="p-1">Target</th><th className="p-1">Qty</th><th className="p-1">Status</th><th className="p-1">Exit</th><th className="p-1">Net P&amp;L</th></tr>
                </thead>
                <tbody>
                  {trades.map((t, i) => (
                    <tr key={`${t.agent}-${t.symbol}-${t.entry_time}-${i}`} className="border-t border-gray-100 dark:border-gray-800">
                      <td className="p-1">{t.agent}</td><td className="p-1 font-medium">{t.symbol}</td><td className="p-1">{t.side}</td>
                      <td className="p-1">{t.entry_time.replace('T', ' ')}</td><td className="p-1">{t.entry}</td><td className="p-1">{t.stop}</td>
                      <td className="p-1">{t.target}</td><td className="p-1">{t.quantity}</td><td className="p-1">{t.status}</td>
                      <td className="p-1">{t.exit_reason ? `${t.exit_reason} @ ${t.exit_price}` : '—'}</td>
                      <td className="p-1">{money(t.net_pnl)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </main>
    </div>
  )
}
