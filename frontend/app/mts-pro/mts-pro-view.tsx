'use client'

import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { NavBar } from '@/components/nav-bar'
import { getMtsProSnapshot, getMtsProTrades, type MtsProSnapshot, type MtsProTrade } from '@/lib/api'

const money = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `₹${v.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`)
const pct = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${v.toFixed(1)}%`)

function StockChart({ stock, positions }: { stock: NonNullable<MtsProSnapshot['market']['watchlist'][number]> | { symbol: string; bars: number[]; vwap_line: number[] }; positions: MtsProSnapshot['open_positions'] }) {
  const W = 720
  const H = 220
  const values = [...stock.bars, ...stock.vwap_line, ...positions.flatMap(p => [p.stop, p.target, p.entry])]
  const lo = Math.min(...values)
  const hi = Math.max(...values)
  const span = hi - lo || 1
  const x = (i: number, n: number) => (n <= 1 ? 0 : (i / (n - 1)) * W)
  const y = (v: number) => H - ((v - lo) / span) * H
  const line = (arr: number[]) => arr.map((v, i) => `${x(i, arr.length).toFixed(1)},${y(v).toFixed(1)}`).join(' ')
  return (
    <div className="mt-4">
      <p className="text-xs font-medium text-gray-500">{stock.symbol} · last {stock.bars.length} five-minute closes, VWAP dashed</p>
      <svg viewBox={`0 0 ${W} ${H}`} className="mt-2 w-full rounded border border-gray-100 dark:border-gray-800">
        <polyline points={line(stock.bars)} fill="none" stroke="#6366f1" strokeWidth="2" />
        <polyline points={line(stock.vwap_line)} fill="none" stroke="#f59e0b" strokeWidth="1.5" strokeDasharray="4 3" />
        {positions.map((p, i) => (
          <g key={i}>
            <line x1={0} x2={W} y1={y(p.entry)} y2={y(p.entry)} stroke="#64748b" strokeWidth="1" />
            <line x1={0} x2={W} y1={y(p.stop)} y2={y(p.stop)} stroke="#ef4444" strokeWidth="1" strokeDasharray="2 2" />
            <line x1={0} x2={W} y1={y(p.target)} y2={y(p.target)} stroke="#10b981" strokeWidth="1" strokeDasharray="2 2" />
          </g>
        ))}
      </svg>
      <p className="mt-1 text-xs text-gray-400">Grey: open entry. Red: stop. Green: target. Dashed amber: VWAP.</p>
    </div>
  )
}

export default function MtsProView() {
  const router = useRouter()
  const [snap, setSnap] = useState<MtsProSnapshot | null>(null)
  const [trades, setTrades] = useState<MtsProTrade[]>([])
  const [selected, setSelected] = useState<string | null>(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    const t = localStorage.getItem('mts_token')
    if (!t) { router.replace('/login'); return }
    const load = () => getMtsProSnapshot(t).then(setSnap).catch(e => setErr(e instanceof Error ? e.message : 'Failed to load MTS PRO'))
    load()
    getMtsProTrades(t).then(setTrades).catch(() => setTrades([]))
    const id = setInterval(load, 60_000)
    return () => clearInterval(id)
  }, [router])

  const board = snap ? { agents: snap.agents, ranking_note: '' } : null
  const watch = snap?.market.watchlist ?? []
  const current = watch.find(w => w.symbol === (selected ?? watch[0]?.symbol)) ?? null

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
            <h2 className="text-sm font-semibold">All agents</h2>
            <p className="mt-1 text-xs text-gray-500">Ranked by net P&amp;L. Each agent trades its own ₹1,00,000 portfolio. Last update: {snap?.market.as_of ?? 'no cycle yet'}</p>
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
        {snap && (
          <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
            <h2 className="text-sm font-semibold">Watchlist (latest cycle)</h2>
            {watch.length === 0 ? (
              <p className="mt-2 text-xs text-gray-500">No market snapshot yet. It fills in during the first market cycle (09:20 IST onward).</p>
            ) : (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-gray-500">
                    <tr><th className="p-1">Stock</th><th className="p-1">Last</th><th className="p-1">Change</th><th className="p-1">VWAP</th><th className="p-1">Price vs VWAP</th><th className="p-1">RSI</th><th className="p-1">Trend</th><th className="p-1">Signals now</th></tr>
                  </thead>
                  <tbody>
                    {watch.map(w => (
                      <tr key={w.symbol} onClick={() => setSelected(w.symbol)} className={`cursor-pointer border-t border-gray-100 hover:bg-gray-50 dark:border-gray-800 dark:hover:bg-gray-800 ${current?.symbol === w.symbol ? 'bg-indigo-50 dark:bg-indigo-950' : ''}`}>
                        <td className="p-1 font-medium">{w.symbol}</td>
                        <td className="p-1">{w.last}</td>
                        <td className={`p-1 ${(w.change_pct ?? 0) < 0 ? 'text-red-600' : 'text-emerald-600'}`}>{pct(w.change_pct)}</td>
                        <td className="p-1">{w.vwap}</td>
                        <td className={`p-1 ${w.last >= w.vwap ? 'text-emerald-600' : 'text-red-600'}`}>{w.last >= w.vwap ? 'above' : 'below'}</td>
                        <td className="p-1">{w.rsi ?? '—'}</td>
                        <td className="p-1">{w.trend}</td>
                        <td className="p-1">{w.signals.length ? w.signals.map(s => <span key={s} className="mr-1 rounded bg-indigo-100 px-1 text-indigo-800 dark:bg-indigo-900 dark:text-indigo-200">{s}</span>) : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {current && <StockChart stock={current} positions={snap.open_positions.filter(p => p.symbol === current.symbol)} />}
          </section>
        )}

        {snap && (
          <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
            <h2 className="text-sm font-semibold">Open positions</h2>
            {snap.open_positions.length === 0 ? (
              <p className="mt-2 text-xs text-gray-500">No open positions.</p>
            ) : (
              <table className="mt-3 w-full text-left text-xs">
                <thead className="text-gray-500"><tr><th className="p-1">Agent</th><th className="p-1">Stock</th><th className="p-1">Side</th><th className="p-1">Entry</th><th className="p-1">Stop</th><th className="p-1">Target</th><th className="p-1">Qty</th><th className="p-1">Since</th></tr></thead>
                <tbody>
                  {snap.open_positions.map((p, i) => (
                    <tr key={`${p.agent}-${p.symbol}-${i}`} className="border-t border-gray-100 dark:border-gray-800">
                      <td className="p-1">{p.agent}</td><td className="p-1 font-medium">{p.symbol}</td><td className="p-1">{p.side}</td>
                      <td className="p-1">{p.entry}</td><td className="p-1">{p.stop}</td><td className="p-1">{p.target}</td>
                      <td className="p-1">{p.quantity}</td><td className="p-1">{p.entry_time.replace('T', ' ')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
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
