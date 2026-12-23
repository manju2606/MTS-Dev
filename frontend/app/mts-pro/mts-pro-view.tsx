'use client'

import { NavBar } from '@/components/nav-bar'

const AGENTS = [
  { name: 'ORB Breakout', strategy: 'Opening range breakout (5, 15 and 30 minute ranges)' },
  { name: 'VWAP Pullback', strategy: 'Trend pullback to VWAP' },
  { name: 'Momentum Breakout', strategy: 'Relative-volume breakout out of consolidation' },
  { name: 'EMA Trend', strategy: 'EMA 9/20/50/200 alignment and pullback entries' },
  { name: 'RSI Mean Reversion', strategy: 'RSI 14 extremes, only outside strong trends' },
  { name: 'Supertrend + ADX', strategy: 'Supertrend direction with ADX trend strength' },
]

export default function MtsProView() {
  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-950">
      <NavBar active="MTS PRO" />
      <main className="mx-auto max-w-5xl space-y-4 p-4">
        <header>
          <h1 className="text-lg font-semibold">MTS PRO</h1>
          <p className="text-xs text-gray-500">
            AI multi-strategy competition: six independent intraday agents, each with its own paper portfolio. Paper trading only; no real broker orders.
          </p>
        </header>
        <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-700 dark:bg-amber-950 dark:text-amber-200">
          Under construction. The agents, portfolios and comparison are not live yet. Nothing on this page trades.
        </div>
        <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
          <h2 className="text-sm font-semibold">Planned agents</h2>
          <table className="mt-3 w-full text-left text-xs">
            <thead className="text-gray-500"><tr><th className="p-1">Agent</th><th className="p-1">Strategy</th><th className="p-1">Status</th></tr></thead>
            <tbody>
              {AGENTS.map(a => (
                <tr key={a.name} className="border-t border-gray-100 dark:border-gray-800">
                  <td className="p-1 font-medium">{a.name}</td><td className="p-1">{a.strategy}</td><td className="p-1 text-gray-500">Not built</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </main>
    </div>
  )
}
