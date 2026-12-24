'use client'

import { useEffect, useMemo, useState } from 'react'
import { SgltSection } from './sglt-section'
import { useRouter } from 'next/navigation'
import { NavBar } from '@/components/nav-bar'
import {
  getMtsProBacktestLatest,
  getMtsProSnapshot,
  getMtsProTrades,
  startMtsProBacktest,
  type MtsProBacktest,
  type MtsProSnapshot,
  type MtsProTrade,
  type MtsProLeaderboard,
  type MtsProBacktestTrade,
} from '@/lib/api'

const money = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `₹${v.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`)
const pct = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${v.toFixed(1)}%`)

type MtsProLeaderboardRow = MtsProLeaderboard['agents'][number]
type WatchRow = MtsProSnapshot['market']['watchlist'][number] & { vs_vwap: number | null; sig_count: number }
type MtsProOpenRow = MtsProSnapshot['open_positions'][number]

type SortApi<T> = { rows: T[]; key: keyof T | null; desc: boolean; toggle: (k: keyof T) => void }

// Sort any table: click a column header to sort by it, click again to reverse.
function useSortable<T extends object>(rows: T[], initial: keyof T): SortApi<T> {
  const [key, setKey] = useState<keyof T | null>(initial)
  const [desc, setDesc] = useState(true)
  const sorted = useMemo(() => {
    if (key === null) return rows
    return [...rows].sort((a, b) => {
      const av = a[key] as unknown
      const bv = b[key] as unknown
      if (av == null && bv == null) return 0
      if (av == null) return 1
      if (bv == null) return -1
      const c = typeof av === 'number' && typeof bv === 'number' ? av - bv : String(av).localeCompare(String(bv))
      return desc ? -c : c
    })
  }, [rows, key, desc])
  const toggle = (k: keyof T) => {
    if (k === key) setDesc(!desc)
    else { setKey(k); setDesc(true) }
  }
  return { rows: sorted, key, desc, toggle }
}

function SortTh<T>({ label, k, sort }: { label: string; k: keyof T & string; sort: SortApi<T> }) {
  return (
    <th className="cursor-pointer select-none p-1 hover:text-zinc-900 dark:hover:text-zinc-100" onClick={() => sort.toggle(k)}>
      {label}{sort.key === k ? (sort.desc ? ' ▼' : ' ▲') : ''}
    </th>
  )
}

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

function EquityCurve({ trades }: { trades: MtsProBacktest['trades'] }) {
  const byDay = new Map<string, number>()
  for (const t of trades) byDay.set(t.day, (byDay.get(t.day) ?? 0) + t.pnl_inr)
  const days = [...byDay.keys()].sort()
  let eq = 0
  const pts = [0, ...days.map(d => (eq += byDay.get(d) ?? 0))]
  if (pts.length < 2) return <p className="text-xs text-gray-500">The equity curve appears once there are trades.</p>
  const W = 720
  const H = 200
  const lo = Math.min(0, ...pts)
  const hi = Math.max(0, ...pts)
  const span = hi - lo || 1
  const x = (i: number) => (i / (pts.length - 1)) * W
  const y = (v: number) => H - ((v - lo) / span) * H
  const line = pts.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ')
  return (
    <div>
      <p className="text-xs text-gray-500">Cumulative P&amp;L across all six agents, in rupees. Ends at {money(pts[pts.length - 1])}.</p>
      <svg viewBox={`0 0 ${W} ${H}`} className="mt-2 w-full rounded border border-gray-100 dark:border-gray-800">
        <line x1={0} x2={W} y1={y(0)} y2={y(0)} stroke="#94a3b8" strokeDasharray="4 3" />
        <polyline points={line} fill="none" stroke={pts[pts.length - 1] >= 0 ? '#10b981' : '#ef4444'} strokeWidth="2" />
      </svg>
    </div>
  )
}

function BacktestDashboard({ token, horizon }: { token: string; horizon: 'intraday' | 'daily' }) {
  const [run, setRun] = useState<MtsProBacktest | null>(null)
  const [agentFilter, setAgentFilter] = useState<string>('ALL')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')

  useEffect(() => {
    if (!token) return
    getMtsProBacktestLatest(token, horizon).then(setRun).catch(() => setRun(null))
  }, [token, horizon])

  useEffect(() => {
    if (!run || run.status !== 'RUNNING') return
    const id = setInterval(() => getMtsProBacktestLatest(token, horizon).then(setRun).catch(() => undefined), 15_000)
    return () => clearInterval(id)
  }, [run, token, horizon])

  const start = async () => {
    setBusy(true)
    setMsg('')
    try {
      const r = await startMtsProBacktest(token, horizon)
      setMsg(r.already_running ? 'A backtest is already running.' : 'Backtest started. It takes several minutes.')
      setRun(await getMtsProBacktestLatest(token, horizon))
    } catch (e) {
      setMsg(e instanceof Error ? e.message : 'Could not start the backtest')
    } finally {
      setBusy(false)
    }
  }

  const trades = (run?.trades ?? []).filter(t => agentFilter === 'ALL' || t.agent === agentFilter)
  const tr = useSortable(trades, 'day')
  const agents = run ? Object.keys(run.summary) : []
  const sumRows = useSortable(
    agents.map(a => ({ agent: a, trades: run?.summary[a]?.trades ?? 0, pnl: run?.summary[a]?.pnl_inr ?? 0 })),
    'pnl',
  )

  return (
    <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold">
            {horizon === 'intraday' ? 'Intraday backtest: five-minute bars, last 60 days' : 'BTST and swing backtest: daily bars, five years'}
          </h2>
          <p className="text-xs text-gray-500">
            {horizon === 'intraday'
              ? 'Six months of five-minute data is not available from the current source, so the window is 60 days. Costs included. P&L in rupees at ₹400 risk per trade.'
              : 'Fixed BTST and swing rules, fills at the next open, one position per stock. Costs included. P&L in rupees at ₹400 risk per trade.'}
          </p>
        </div>
        <button onClick={start} disabled={busy || run?.status === 'RUNNING'}
          className="rounded bg-zinc-900 px-3 py-1.5 text-xs text-white disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900">
          {run?.status === 'RUNNING' ? 'Running…' : 'Run backtest'}
        </button>
      </div>
      {msg && <p className="mt-2 text-xs text-gray-600">{msg}</p>}
      {!run && <p className="mt-3 text-xs text-gray-500">No backtest has been run yet.</p>}
      {run && (
        <div className="mt-3 space-y-4">
          <p className="text-xs text-gray-500">
            Status {run.status}{run.error ? ` · ${run.error}` : ''} · {run.symbols} stocks · {run.days} trading days
            {run.first_day ? ` · ${run.first_day} to ${run.last_day}` : ''} · run at {run.created_at.replace('T', ' ')}
          </p>
          {run.status === 'DONE' && (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-gray-500">
                    <tr><SortTh<{ agent: string; trades: number; pnl: number }> label="Agent" k="agent" sort={sumRows} /><SortTh<{ agent: string; trades: number; pnl: number }> label="Trades" k="trades" sort={sumRows} /><th className="p-1">Win rate</th><th className="p-1">Gross per trade</th><th className="p-1">Cost per trade</th><th className="p-1">Net per trade</th><th className="p-1">Profit factor</th><th className="p-1">P&amp;L</th><th className="p-1">Max drawdown</th><th className="p-1">Sample</th></tr>
                  </thead>
                  <tbody>
                    {sumRows.rows.map(({ agent: a }) => {
                      const s = run.summary[a]
                      return (
                        <tr key={a} className="border-t border-gray-100 dark:border-gray-800">
                          <td className="p-1 font-medium">{a}</td>
                          <td className="p-1">{s.trades}</td>
                          <td className="p-1">{pct(s.win_rate_pct)}</td>
                          <td className="p-1">{s.expectancy_gross_r ?? '—'} R</td>
                          <td className="p-1">{s.average_cost_r ?? '—'} R</td>
                          <td className="p-1">{s.expectancy_r ?? '—'} R</td>
                          <td className="p-1">{s.profit_factor ?? '—'}</td>
                          <td className={`p-1 ${s.pnl_inr < 0 ? 'text-red-600' : 'text-emerald-600'}`}>{money(s.pnl_inr)}</td>
                          <td className="p-1">{money(s.max_drawdown_inr)}</td>
                          <td className="p-1">{s.enough_sample ? 'enough' : 'too few'}</td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
              <EquityCurve trades={run.trades} />
              <div>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-xs font-semibold">Every trade ({trades.length})</h3>
                  <select value={agentFilter} onChange={e => setAgentFilter(e.target.value)} className="rounded border border-gray-300 px-2 py-1 text-xs dark:border-gray-700 dark:bg-gray-900">
                    <option value="ALL">All agents</option>
                    {agents.map(a => <option key={a} value={a}>{a}</option>)}
                  </select>
                </div>
                <div className="mt-2 max-h-96 overflow-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="sticky top-0 bg-white text-gray-500 dark:bg-gray-900">
                      <tr><SortTh<MtsProBacktestTrade> label="Day" k="day" sort={tr} /><SortTh<MtsProBacktestTrade> label="Agent" k="agent" sort={tr} /><SortTh<MtsProBacktestTrade> label="Stock" k="symbol" sort={tr} /><th className="p-1">Side</th><SortTh<MtsProBacktestTrade> label="Fill" k="fill" sort={tr} /><SortTh<MtsProBacktestTrade> label="Exit" k="exit" sort={tr} /><SortTh<MtsProBacktestTrade> label="Outcome" k="outcome" sort={tr} /><SortTh<MtsProBacktestTrade> label="Net R" k="r_net" sort={tr} /><SortTh<MtsProBacktestTrade> label="P&amp;L" k="pnl_inr" sort={tr} /></tr>
                    </thead>
                    <tbody>
                      {tr.rows.map((t, i) => (
                        <tr key={`${t.day}-${t.agent}-${t.symbol}-${i}`} className="border-t border-gray-100 dark:border-gray-800">
                          <td className="p-1">{t.day}</td><td className="p-1">{t.agent}</td><td className="p-1 font-medium">{t.symbol}</td>
                          <td className="p-1">{t.side ?? 'BUY'}</td><td className="p-1">{t.fill}</td><td className="p-1">{t.exit}{t.exit_day ? ` (${t.exit_day})` : ''}</td>
                          <td className="p-1">{t.outcome}</td><td className="p-1">{t.r_net}</td>
                          <td className={`p-1 ${t.pnl_inr < 0 ? 'text-red-600' : 'text-emerald-600'}`}>{money(t.pnl_inr)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      )}
    </section>
  )
}

export default function MtsProView() {
  const router = useRouter()
  const [token, setToken] = useState('')
  const [snap, setSnap] = useState<MtsProSnapshot | null>(null)
  const [trades, setTrades] = useState<MtsProTrade[]>([])
  const [selected, setSelected] = useState<string | null>(null)
  const [agentPick, setAgentPick] = useState<string | null>(null)
  const [mtsTab, setMtsTab] = useState<'agents' | 'sglt'>('agents')
  const [err, setErr] = useState('')

  useEffect(() => {
    const t = localStorage.getItem('mts_token')
    if (!t) { router.replace('/login'); return }
    setToken(t)
    const load = () => getMtsProSnapshot(t).then(setSnap).catch(e => setErr(e instanceof Error ? e.message : 'Failed to load MTS PRO'))
    load()
    getMtsProTrades(t).then(setTrades).catch(() => setTrades([]))
    const id = setInterval(load, 60_000)
    return () => clearInterval(id)
  }, [router])

  const board = snap ? { agents: snap.agents, ranking_note: '' } : null
  const watch = snap?.market.watchlist ?? []
  const watchRows = useMemo(
    () => watch.map(w => ({ ...w, vs_vwap: w.vwap ? ((w.last - w.vwap) / w.vwap) * 100 : null, sig_count: w.signals.length })),
    [watch],
  )
  const wl = useSortable(watchRows, 'change_pct')
  const lb = useSortable(snap?.agents ?? [], 'net_pnl')
  const op = useSortable(snap?.open_positions ?? [], 'symbol')
  const shownTrades = agentPick ? trades.filter(t => t.agent === agentPick) : trades
  const rt = useSortable(shownTrades, 'entry_time')
  const current = watch.find(w => w.symbol === (selected ?? watch[0]?.symbol)) ?? null

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-950">
      <NavBar active="MTS PRO" />
      <main className="mx-auto max-w-6xl space-y-4 p-4">
        <div className="flex gap-1 border-b border-gray-200 dark:border-gray-800">
          {([
            ['agents', 'Agents and trades'],
            ['sglt', 'SGLT (paper)'],
          ] as const).map(([key, label]) => (
            <button
              key={key}
              onClick={() => setMtsTab(key)}
              className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${
                mtsTab === key
                  ? 'border-blue-600 text-blue-600 dark:border-blue-400 dark:text-blue-400'
                  : 'border-transparent text-gray-500 hover:text-gray-800 dark:text-gray-400 dark:hover:text-gray-200'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        {mtsTab === 'sglt' && token && <SgltSection token={token} />}
        {mtsTab === 'agents' && (<>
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
                    <SortTh<MtsProLeaderboardRow> label="Agent" k="name" sort={lb} /><SortTh<MtsProLeaderboardRow> label="Capital" k="capital" sort={lb} /><SortTh<MtsProLeaderboardRow> label="Net P&amp;L" k="net_pnl" sort={lb} /><SortTh<MtsProLeaderboardRow> label="Return" k="net_return_pct" sort={lb} />
                    <SortTh<MtsProLeaderboardRow> label="Trades" k="trades" sort={lb} /><SortTh<MtsProLeaderboardRow> label="Win rate" k="win_rate_pct" sort={lb} /><SortTh<MtsProLeaderboardRow> label="Profit factor" k="profit_factor" sort={lb} />
                    <SortTh<MtsProLeaderboardRow> label="Expectancy" k="expectancy" sort={lb} /><SortTh<MtsProLeaderboardRow> label="Max drawdown" k="max_drawdown" sort={lb} /><SortTh<MtsProLeaderboardRow> label="Open" k="open_positions" sort={lb} /><SortTh<MtsProLeaderboardRow> label="Sample" k="enough_sample" sort={lb} />
                  </tr>
                </thead>
                <tbody>
                  {lb.rows.map(a => (
                    <tr
                      key={a.key}
                      onClick={() => setAgentPick(agentPick === a.key ? null : a.key)}
                      title="Click to show this agent's trades"
                      className={`cursor-pointer border-t border-gray-100 hover:bg-gray-50 dark:border-gray-800 dark:hover:bg-gray-800 ${agentPick === a.key ? 'bg-blue-50 dark:bg-blue-950' : ''}`}
                    >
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
                    <tr><SortTh<WatchRow> label="Stock" k="symbol" sort={wl} /><SortTh<WatchRow> label="Last" k="last" sort={wl} /><SortTh<WatchRow> label="Change" k="change_pct" sort={wl} /><SortTh<WatchRow> label="VWAP" k="vwap" sort={wl} /><SortTh<WatchRow> label="Price vs VWAP" k="vs_vwap" sort={wl} /><SortTh<WatchRow> label="RSI" k="rsi" sort={wl} /><SortTh<WatchRow> label="Trend" k="trend" sort={wl} /><SortTh<WatchRow> label="Signals now" k="sig_count" sort={wl} /></tr>
                  </thead>
                  <tbody>
                    {wl.rows.map(w => (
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
                <thead className="text-gray-500"><tr><SortTh<MtsProOpenRow> label="Agent" k="agent" sort={op} /><SortTh<MtsProOpenRow> label="Stock" k="symbol" sort={op} /><SortTh<MtsProOpenRow> label="Side" k="side" sort={op} /><SortTh<MtsProOpenRow> label="Entry" k="entry" sort={op} /><SortTh<MtsProOpenRow> label="Stop" k="stop" sort={op} /><SortTh<MtsProOpenRow> label="Target" k="target" sort={op} /><SortTh<MtsProOpenRow> label="Qty" k="quantity" sort={op} /><SortTh<MtsProOpenRow> label="Since" k="entry_time" sort={op} /></tr></thead>
                <tbody>
                  {op.rows.map((p, i) => (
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

        {token && <BacktestDashboard token={token} horizon="intraday" />}
        {token && <BacktestDashboard token={token} horizon="daily" />}

        <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">
              {agentPick ? `Trades: ${snap?.agents.find(a => a.key === agentPick)?.name ?? agentPick}` : 'Recent trades (all agents)'}
            </h2>
            {agentPick && (
              <button onClick={() => setAgentPick(null)} className="rounded border border-gray-300 px-2 py-1 text-xs hover:bg-gray-100 dark:border-gray-700 dark:hover:bg-gray-800">
                Show all agents
              </button>
            )}
          </div>
          {trades.length === 0 ? (
            <p className="mt-2 text-xs text-gray-500">{agentPick ? 'This agent has no trades yet.' : 'No MTS PRO trades yet. The agents trade during market hours on fresh five-minute bars.'}</p>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-gray-500">
                  <tr><SortTh<MtsProTrade> label="Agent" k="agent" sort={rt} /><SortTh<MtsProTrade> label="Symbol" k="symbol" sort={rt} /><SortTh<MtsProTrade> label="Side" k="side" sort={rt} /><SortTh<MtsProTrade> label="Entry date" k="entry_date" sort={rt} /><SortTh<MtsProTrade> label="Entry time" k="entry_time" sort={rt} /><SortTh<MtsProTrade> label="Call price" k="call_price" sort={rt} /><SortTh<MtsProTrade> label="Qty" k="quantity" sort={rt} /><SortTh<MtsProTrade> label="Invested" k="invested" sort={rt} /><SortTh<MtsProTrade> label="Stop" k="stop" sort={rt} /><SortTh<MtsProTrade> label="Target" k="target" sort={rt} /><SortTh<MtsProTrade> label="Status" k="status" sort={rt} /><SortTh<MtsProTrade> label="Exit" k="exit_price" sort={rt} /><SortTh<MtsProTrade> label="Net P&amp;L" k="net_pnl" sort={rt} /><SortTh<MtsProTrade> label="P&amp;L %" k="pnl_pct" sort={rt} /><SortTh<MtsProTrade> label="Agent balance" k="balance_after" sort={rt} /></tr>
                </thead>
                <tbody>
                  {rt.rows.map((t, i) => (
                    <tr key={`${t.agent}-${t.symbol}-${t.entry_time}-${i}`} className="border-t border-gray-100 dark:border-gray-800">
                      <td className="p-1">{t.agent}</td><td className="p-1 font-medium">{t.symbol}</td><td className="p-1">{t.side}</td>
                      <td className="p-1">{t.entry_date}</td><td className="p-1">{t.entry_time.slice(11, 19)}</td>
                      <td className="p-1">{t.call_price}</td><td className="p-1">{t.quantity}</td><td className="p-1">{money(t.invested)}</td>
                      <td className="p-1">{t.stop}</td><td className="p-1">{t.target}</td><td className="p-1">{t.status}</td>
                      <td className="p-1">{t.exit_reason ? `${t.exit_reason} @ ${t.exit_price}` : '—'}</td>
                      <td className="p-1">{money(t.net_pnl)}</td>
                      <td className="p-1">{t.pnl_pct == null ? '—' : `${t.pnl_pct.toFixed(2)}%`}</td>
                      <td className="p-1">{money(t.balance_after)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
        </>)}
      </main>
    </div>
  )
}
