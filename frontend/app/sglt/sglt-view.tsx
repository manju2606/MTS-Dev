'use client'

// SGLT — Stage-Gated Level Trading.
// One screen that combines: stage gates, agents, strategies, stocks for trade,
// watchlist, trading levels, profile, trade history and backtesting.
// All data comes from existing endpoints; nothing here is new backend logic.

import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useCallback, useEffect, useRef, useState } from 'react'
import { NavBar } from '@/components/nav-bar'
import {
  getMe, getTopPicks, getDiscoveryStatus, listTrades, getPortfolio, getWatchlist, addToWatchlist,
  removeFromWatchlist, listStrategies, backtestStrategy, getStrategyDashboard, getStrategyDashboardLevels,
  getMarketOverview, getSotDToday, getGoldenEggToday, getGoldenStockLatest, getBTSTLatest, getKotegawaLatest,
} from '@/lib/api'
import type {
  User, StockScore, DiscoveryStatus, Trade, PortfolioData, WatchlistItem, Strategy,
  StrategyBacktestResult, StrategyDashboardRow, StrategyDashboardLevelsRow, MarketOverviewData,
} from '@/lib/api'
import { readPageCache, writePageCache } from '@/lib/page-cache'

// ── Stage-gate thresholds (tune here) ─────────────────────────────────────────
// Gate 1 Market   : Nifty 50 day change >= minNiftyChg AND India VIX < maxVix
// Gate 2 Agents   : at least minAgents engines LIVE
// Gate 3 Setup    : top-pick score >= minScore with a BUY signal
// Gate 4 Levels   : top-pick risk/reward >= minRR
// A stock is READY only when it clears Gates 3 and 4.
const GATE = { minNiftyChg: -0.5, maxVix: 20, minAgents: 3, minScore: 70, minRR: 2 }

const CACHE_KEY = 'sglt'
const REFRESH_MS = 30_000

type GateState = 'PASS' | 'CAUTION' | 'FAIL' | 'WAIT'
type AgentStatus = 'LIVE' | 'IDLE' | 'OFF'
type AgentRow = { name: string; kind: string; status: AgentStatus; detail: string }

type SgltData = {
  user: User | null
  picks: StockScore[]
  discovery: DiscoveryStatus | null
  trades: Trade[]
  portfolio: PortfolioData | null
  watchlist: WatchlistItem[]
  strategies: Strategy[]
  mcxAgents: StrategyDashboardRow[]
  levels: StrategyDashboardLevelsRow[]
  stockAgents: Record<string, boolean>
  market: MarketOverviewData | null
  fetchedAt: number
}

// ── Formatting ────────────────────────────────────────────────────────────────

function fmtInr(n: number | null | undefined, digits = 2): string {
  return n == null || Number.isNaN(n) ? '—' : n.toLocaleString('en-IN', { minimumFractionDigits: digits, maximumFractionDigits: digits })
}

function fmtPct(n: number | null | undefined): string {
  return n == null ? '—' : `${n >= 0 ? '+' : ''}${n.toFixed(2)}%`
}

function fmtTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('en-IN', {
    timeZone: 'Asia/Kolkata', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false,
  })
}

function pnlClass(n: number | null | undefined): string {
  if (n == null) return 'text-zinc-500'
  return n >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-500 dark:text-red-400'
}

const GATE_STYLE: Record<GateState, string> = {
  PASS:    'border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300',
  CAUTION: 'border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-300',
  FAIL:    'border-red-300 bg-red-50 text-red-800 dark:border-red-800 dark:bg-red-950/40 dark:text-red-300',
  WAIT:    'border-zinc-200 bg-white text-zinc-500 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-400',
}

const AGENT_STYLE: Record<AgentStatus, string> = {
  LIVE: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/60 dark:text-emerald-300',
  IDLE: 'bg-amber-100 text-amber-800 dark:bg-amber-900/60 dark:text-amber-300',
  OFF:  'bg-zinc-100 text-zinc-500 dark:bg-zinc-800 dark:text-zinc-400',
}

// ── Gate logic ────────────────────────────────────────────────────────────────

function findIndex(m: MarketOverviewData | null, re: RegExp) {
  return m?.indices.find(i => re.test(i.name)) ?? null
}

function marketGate(m: MarketOverviewData | null): GateState {
  const nifty = findIndex(m, /nifty\s*50/i) ?? m?.indices[0] ?? null
  const vix = findIndex(m, /vix/i)
  if (!nifty || !vix) return 'WAIT'
  if (nifty.change_pct >= GATE.minNiftyChg && vix.price < GATE.maxVix) return 'PASS'
  if (nifty.change_pct >= GATE.minNiftyChg - 1 && vix.price < GATE.maxVix + 5) return 'CAUTION'
  return 'FAIL'
}

function buildAgents(d: SgltData): AgentRow[] {
  const rows: AgentRow[] = []
  const disc = d.discovery
  rows.push({
    name: 'Discovery Engine', kind: 'Stock scanner',
    status: !disc ? 'OFF' : disc.is_running ? 'LIVE' : disc.scheduler_active ? 'IDLE' : 'OFF',
    detail: disc ? `${disc.stocks_scanned} scanned · universe ${disc.universe_size}` : 'No status',
  })
  const stockLabels: Record<string, string> = {
    sotd: 'Stock of the Day', goldenEgg: 'Golden Egg', goldenStock: 'Golden Stock', btst: 'BTST', kotegawa: 'Kotegawa Reversal',
  }
  for (const [key, label] of Object.entries(stockLabels)) {
    const present = d.stockAgents[key] === true
    rows.push({ name: label, kind: 'Stock agent', status: present ? 'LIVE' : 'OFF', detail: present ? 'Latest pick loaded' : 'No pick today' })
  }
  for (const a of d.mcxAgents) {
    rows.push({
      name: a.name, kind: 'MCX strategy',
      status: a.available ? (a.can_trade ? 'LIVE' : 'IDLE') : 'OFF',
      detail: `${a.signal_label ?? 'NO TRADE'} · score ${a.score_pct ?? '—'}%`,
    })
  }
  for (const s of d.strategies) {
    rows.push({
      name: s.name, kind: 'My strategy',
      status: s.is_active ? 'LIVE' : 'OFF',
      detail: `${s.action} · ${s.conditions.length} condition${s.conditions.length === 1 ? '' : 's'}`,
    })
  }
  return rows
}

function stageFor(p: StockScore): 'READY' | 'WATCH' | 'SKIP' {
  const buy = p.signal === 'BUY' || p.signal === 'STRONG_BUY'
  const scoreOk = p.score >= GATE.minScore
  const rrOk = p.risk_reward_ratio >= GATE.minRR
  if (buy && scoreOk && rrOk) return 'READY'
  if (scoreOk || rrOk) return 'WATCH'
  return 'SKIP'
}

const STAGE_STYLE: Record<'READY' | 'WATCH' | 'SKIP', string> = {
  READY: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/60 dark:text-emerald-300',
  WATCH: 'bg-amber-100 text-amber-800 dark:bg-amber-900/60 dark:text-amber-300',
  SKIP:  'bg-zinc-100 text-zinc-500 dark:bg-zinc-800 dark:text-zinc-400',
}

// ── Small UI pieces ───────────────────────────────────────────────────────────

function Section({ title, right, children, className = '' }: {
  title: string; right?: React.ReactNode; children: React.ReactNode; className?: string
}) {
  return (
    <section className={`rounded-xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900 ${className}`}>
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-zinc-900 dark:text-zinc-50">{title}</h2>
        {right}
      </div>
      {children}
    </section>
  )
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className="py-6 text-center text-xs text-zinc-400">{children}</p>
}

function Stat({ label, value, cls = '' }: { label: string; value: React.ReactNode; cls?: string }) {
  return (
    <div className="rounded-lg bg-zinc-50 px-3 py-2 dark:bg-zinc-800/60">
      <p className="text-[10px] uppercase tracking-wide text-zinc-400">{label}</p>
      <p className={`mt-0.5 text-sm font-semibold tabular-nums text-zinc-900 dark:text-zinc-50 ${cls}`}>{value}</p>
    </div>
  )
}

function EquityChart({ points }: { points: { date: string; value: number }[] }) {
  if (points.length < 2) return <Empty>No equity data for this run.</Empty>
  const vals = points.map(p => p.value)
  const min = Math.min(...vals)
  const max = Math.max(...vals)
  const span = max - min || 1
  const W = 600
  const H = 140
  const pts = points
    .map((p, i) => `${(i / (points.length - 1)) * W},${H - ((p.value - min) / span) * H}`)
    .join(' ')
  const up = vals[vals.length - 1] >= vals[0]
  return (
    <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="h-36 w-full">
      <polyline fill="none" strokeWidth={2} stroke={up ? '#10b981' : '#ef4444'} points={pts} />
    </svg>
  )
}

// ── Main view ─────────────────────────────────────────────────────────────────

export function SgltView({ embedded = false }: { embedded?: boolean } = {}) {
  const router = useRouter()
  const tokenRef = useRef('')

  const [data, setData] = useState<SgltData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [sigFilter, setSigFilter] = useState<'ALL' | 'BUY'>('ALL')
  const [newSymbol, setNewSymbol] = useState('')
  const [watchErr, setWatchErr] = useState<string | null>(null)

  // Backtest state
  const [btStrategy, setBtStrategy] = useState('')
  const [btSymbol, setBtSymbol] = useState('')
  const [btPeriod, setBtPeriod] = useState<'1y' | '2y' | '3y'>('1y')
  const [btRunning, setBtRunning] = useState(false)
  const [btResult, setBtResult] = useState<StrategyBacktestResult | null>(null)
  const [btError, setBtError] = useState<string | null>(null)

  const load = useCallback(async (token: string) => {
    setLoading(true)
    const [user, picks, discovery, trades, portfolio, watchlist, strategies, dash, levels, sotd, ge, gs, btst, kot] = await Promise.all([
      getMe(token).catch(() => null),
      getTopPicks(token, 15, undefined, 0).catch(() => [] as StockScore[]),
      getDiscoveryStatus(token).catch(() => null),
      listTrades(token).catch(() => [] as Trade[]),
      getPortfolio(token).catch(() => null),
      getWatchlist(token).catch(() => [] as WatchlistItem[]),
      listStrategies(token).catch(() => [] as Strategy[]),
      getStrategyDashboard(token).catch(() => null),
      getStrategyDashboardLevels(token).catch(() => null),
      getSotDToday(token).catch(() => null),
      getGoldenEggToday(token).catch(() => null),
      getGoldenStockLatest(token).catch(() => null),
      getBTSTLatest(token).catch(() => null),
      getKotegawaLatest(token).catch(() => null),
    ])

    const next: SgltData = {
      user,
      picks,
      discovery,
      trades,
      portfolio,
      watchlist,
      strategies,
      mcxAgents: dash?.ranked ?? [],
      levels: levels?.rows ?? [],
      stockAgents: {
        sotd: Boolean(sotd), goldenEgg: Boolean(ge), goldenStock: Boolean(gs), btst: Boolean(btst), kotegawa: Boolean(kot),
      },
      market: null,
      fetchedAt: Date.now(),
    }
    if (!user && picks.length === 0) setError('Could not load SGLT data. Check that the backend is running.')
    else setError(null)

    // Market overview is a slow live fetch — attach it when it arrives.
    getMarketOverview(token)
      .then(m => setData(prev => {
        const merged = { ...(prev ?? next), market: m }
        writePageCache(CACHE_KEY, merged)
        return merged
      }))
      .catch(() => {})

    setData(prev => {
      const merged = { ...next, market: prev?.market ?? null }
      writePageCache(CACHE_KEY, merged)
      return merged
    })
    setLoading(false)
  }, [])

  const refreshWatchlist = useCallback(async () => {
    try {
      const wl = await getWatchlist(tokenRef.current)
      setData(prev => (prev ? { ...prev, watchlist: wl } : prev))
    } catch { /* keep current list */ }
  }, [])

  useEffect(() => {
    const t = localStorage.getItem('mts_token')
    if (!t) { router.replace('/login'); return }
    tokenRef.current = t

    // Show last-known data instantly, then refresh.
    const cached = readPageCache<SgltData>(CACHE_KEY)
    if (cached) setData(cached)

    load(t)
    const id = setInterval(() => load(t), REFRESH_MS)
    return () => clearInterval(id)
  }, [router, load])

  // Backtest selections fall back to the first strategy / top pick until the user chooses.
  const activeStrategy = btStrategy || data?.strategies[0]?.id || ''
  const activeSymbol = btSymbol || data?.picks[0]?.symbol || ''

  async function addSymbol(e: React.FormEvent) {
    e.preventDefault()
    const sym = newSymbol.trim().toUpperCase()
    if (!sym) return
    setWatchErr(null)
    try {
      await addToWatchlist(tokenRef.current, sym)
      setNewSymbol('')
      await refreshWatchlist()
    } catch (err) {
      setWatchErr(err instanceof Error ? err.message : 'Could not add symbol')
    }
  }

  async function dropSymbol(sym: string) {
    try {
      await removeFromWatchlist(tokenRef.current, sym)
      await refreshWatchlist()
    } catch { /* ignore; list refresh will show state */ }
  }

  async function runBacktest() {
    if (!activeStrategy || !activeSymbol.trim()) return
    setBtRunning(true)
    setBtError(null)
    setBtResult(null)
    // Backtests use Yahoo-style tickers; add .NS for bare NSE symbols.
    const sym = activeSymbol.trim().toUpperCase()
    const ticker = sym.includes('.') ? sym : `${sym}.NS`
    try {
      setBtResult(await backtestStrategy(tokenRef.current, activeStrategy, ticker, btPeriod))
    } catch (err) {
      setBtError(err instanceof Error ? err.message : 'Backtest failed')
    } finally {
      setBtRunning(false)
    }
  }

  // ── Derived values ──────────────────────────────────────────────────────────
  const agents = data ? buildAgents(data) : []
  const liveAgents = agents.filter(a => a.status === 'LIVE').length
  const g1 = data ? marketGate(data.market) : 'WAIT'
  const g2: GateState = !data ? 'WAIT' : liveAgents >= GATE.minAgents ? 'PASS' : liveAgents >= 1 ? 'CAUTION' : 'FAIL'
  const topPick = data?.picks[0] ?? null
  const g3: GateState = !topPick ? 'WAIT' : stageFor(topPick) === 'READY' ? 'PASS' : topPick.score >= GATE.minScore - 10 ? 'CAUTION' : 'FAIL'
  const g4: GateState = !topPick ? 'WAIT' : topPick.risk_reward_ratio >= GATE.minRR ? 'PASS' : topPick.risk_reward_ratio >= GATE.minRR * 0.75 ? 'CAUTION' : 'FAIL'
  const gates: { label: string; hint: string; state: GateState }[] = [
    { label: 'Gate 1 · Market', hint: `Nifty ≥ ${GATE.minNiftyChg}% & VIX < ${GATE.maxVix}`, state: g1 },
    { label: 'Gate 2 · Agents', hint: `≥ ${GATE.minAgents} agents LIVE (${liveAgents} now)`, state: g2 },
    { label: 'Gate 3 · Setup', hint: `Score ≥ ${GATE.minScore} with BUY`, state: g3 },
    { label: 'Gate 4 · Levels', hint: `Risk/reward ≥ ${GATE.minRR}`, state: g4 },
  ]
  const passedGates = gates.filter(g => g.state === 'PASS').length

  const visiblePicks = (data?.picks ?? []).filter(p =>
    sigFilter === 'ALL' ? true : p.signal === 'BUY' || p.signal === 'STRONG_BUY',
  )
  const closedTrades = (data?.trades ?? [])
    .filter(t => t.status === 'closed')
    .sort((a, b) => (b.closed_at ?? b.created_at).localeCompare(a.closed_at ?? a.created_at))
  const realizedFromTrades = closedTrades.reduce((s, t) => s + (t.pnl ?? 0), 0)
  const summary = data?.portfolio?.summary ?? null

  return (
    <div className={embedded ? '' : 'min-h-screen bg-zinc-50 dark:bg-zinc-950'}>
      {!embedded && <NavBar active="SGLT" />}
      <main className={embedded ? '' : 'mx-auto max-w-7xl px-4 py-6'}>

        {/* Header */}
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold text-amber-800 dark:bg-amber-900/60 dark:text-amber-300">SGLT (paper)</span>
              <h1 className="text-lg font-semibold text-zinc-900 dark:text-zinc-50">Agents and trades</h1>
            </div>
            <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">SGLT: Stage-Gated Level Trading (paper only)</p>
            <p className="mt-0.5 text-xs text-zinc-400">
              {passedGates}/4 gates clear
              {data ? ` · updated ${fmtTime(new Date(data.fetchedAt).toISOString())}` : ''}
              {' · auto-refresh 30s'}
            </p>
          </div>
          <button
            onClick={() => tokenRef.current && load(tokenRef.current)}
            disabled={loading}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            {loading ? 'Refreshing…' : 'Refresh'}
          </button>
        </div>

        {error && (
          <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
            {error}
          </div>
        )}

        {/* Stage gates */}
        <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-4">
          {gates.map(g => (
            <div key={g.label} className={`rounded-xl border p-3 ${GATE_STYLE[g.state]}`}>
              <div className="flex items-center justify-between">
                <p className="text-xs font-semibold">{g.label}</p>
                <span className="text-[10px] font-bold tracking-wide">{g.state}</span>
              </div>
              <p className="mt-1 text-[11px] opacity-80">{g.hint}</p>
            </div>
          ))}
        </div>

        <div className="grid gap-4 lg:grid-cols-3">
          {/* Left column: picks, levels, history, backtest */}
          <div className="space-y-4 lg:col-span-2">

            {/* Stocks for trade */}
            <Section
              title="Stocks for Trade"
              right={
                <div className="flex gap-1">
                  {(['ALL', 'BUY'] as const).map(f => (
                    <button key={f} onClick={() => setSigFilter(f)}
                      className={`rounded-md px-2 py-1 text-[11px] font-medium ${sigFilter === f
                        ? 'bg-indigo-600 text-white'
                        : 'bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300'}`}>
                      {f === 'ALL' ? 'All' : 'Buy only'}
                    </button>
                  ))}
                </div>
              }
            >
              {visiblePicks.length === 0 ? (
                <Empty>{loading ? 'Loading picks…' : 'No picks available right now.'}</Empty>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-zinc-100 text-left text-zinc-400 dark:border-zinc-800">
                        <th className="py-2 pr-2 font-medium">Symbol</th>
                        <th className="py-2 pr-2 font-medium">Stage</th>
                        <th className="py-2 pr-2 text-right font-medium">Score</th>
                        <th className="py-2 pr-2 text-right font-medium">Entry</th>
                        <th className="py-2 pr-2 text-right font-medium">SL</th>
                        <th className="py-2 pr-2 text-right font-medium">Target</th>
                        <th className="py-2 pr-2 text-right font-medium">R:R</th>
                        <th className="py-2 text-right font-medium">Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {visiblePicks.map(p => {
                        const stage = stageFor(p)
                        return (
                          <tr key={p.id} className="border-b border-zinc-50 dark:border-zinc-800/60">
                            <td className="py-2 pr-2">
                              <p className="font-semibold text-zinc-900 dark:text-zinc-50">{p.symbol}</p>
                              <p className="text-[10px] text-zinc-400">{p.sector || p.signal}</p>
                            </td>
                            <td className="py-2 pr-2">
                              <span className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${STAGE_STYLE[stage]}`}>{stage}</span>
                            </td>
                            <td className="py-2 pr-2 text-right tabular-nums">{p.score.toFixed(0)}</td>
                            <td className="py-2 pr-2 text-right tabular-nums">{fmtInr(p.entry_price)}</td>
                            <td className="py-2 pr-2 text-right tabular-nums text-red-500">{fmtInr(p.stop_loss)}</td>
                            <td className="py-2 pr-2 text-right tabular-nums text-emerald-600 dark:text-emerald-400">{fmtInr(p.targets?.[0])}</td>
                            <td className="py-2 pr-2 text-right tabular-nums">{p.risk_reward_ratio.toFixed(2)}</td>
                            <td className="py-2 text-right whitespace-nowrap">
                              <Link href={`/trade?symbol=${encodeURIComponent(p.symbol)}`}
                                className="mr-2 text-indigo-500 hover:text-indigo-700">Trade</Link>
                              <button
                                onClick={async () => {
                                  try { await addToWatchlist(tokenRef.current, p.symbol); await refreshWatchlist() } catch { /* already listed */ }
                                }}
                                className="text-zinc-500 hover:text-zinc-800 dark:hover:text-zinc-200">+ Watch</button>
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </Section>

            {/* Trading levels */}
            <Section title="Trading Levels" right={<Link href="/mcx-strategy-dashboard" className="text-xs text-indigo-500 hover:text-indigo-700">Strategy dashboard →</Link>}>
              {!data || data.levels.length === 0 ? (
                <Empty>{loading ? 'Loading levels…' : 'No live levels available.'}</Empty>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-zinc-100 text-left text-zinc-400 dark:border-zinc-800">
                        <th className="py-2 pr-2 font-medium">Contract</th>
                        <th className="py-2 pr-2 text-right font-medium">LTP</th>
                        <th className="py-2 pr-2 text-right font-medium">Chg</th>
                        <th className="py-2 pr-2 text-right font-medium">S2</th>
                        <th className="py-2 pr-2 text-right font-medium">S1</th>
                        <th className="py-2 pr-2 text-right font-medium">Pivot</th>
                        <th className="py-2 pr-2 text-right font-medium">R1</th>
                        <th className="py-2 pr-2 text-right font-medium">R2</th>
                        <th className="py-2 text-right font-medium">Day L–H</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.levels.map(r => (
                        <tr key={r.contract} className="border-b border-zinc-50 dark:border-zinc-800/60">
                          <td className="py-2 pr-2 font-semibold text-zinc-900 dark:text-zinc-50">{r.icon} {r.name}</td>
                          <td className="py-2 pr-2 text-right tabular-nums">{fmtInr(r.ltp)}</td>
                          <td className={`py-2 pr-2 text-right tabular-nums ${pnlClass(r.change_pct)}`}>{fmtPct(r.change_pct)}</td>
                          <td className="py-2 pr-2 text-right tabular-nums text-red-500">{fmtInr(r.s2)}</td>
                          <td className="py-2 pr-2 text-right tabular-nums text-red-500">{fmtInr(r.s1)}</td>
                          <td className="py-2 pr-2 text-right tabular-nums text-amber-600 dark:text-amber-400">{fmtInr(r.pivot)}</td>
                          <td className="py-2 pr-2 text-right tabular-nums text-emerald-600 dark:text-emerald-400">{fmtInr(r.r1)}</td>
                          <td className="py-2 pr-2 text-right tabular-nums text-emerald-600 dark:text-emerald-400">{fmtInr(r.r2)}</td>
                          <td className="py-2 text-right tabular-nums text-zinc-500">{fmtInr(r.day_low)}–{fmtInr(r.day_high)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Section>

            {/* Trade history */}
            <Section
              title="Trading History"
              right={<span className={`text-xs font-semibold tabular-nums ${pnlClass(realizedFromTrades)}`}>Realized {fmtInr(realizedFromTrades)}</span>}
            >
              {closedTrades.length === 0 ? (
                <Empty>{loading ? 'Loading trades…' : 'No closed trades yet.'}</Empty>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-zinc-100 text-left text-zinc-400 dark:border-zinc-800">
                        <th className="py-2 pr-2 font-medium">Closed</th>
                        <th className="py-2 pr-2 font-medium">Symbol</th>
                        <th className="py-2 pr-2 font-medium">Side</th>
                        <th className="py-2 pr-2 font-medium">Mode</th>
                        <th className="py-2 pr-2 text-right font-medium">Entry</th>
                        <th className="py-2 pr-2 text-right font-medium">Exit</th>
                        <th className="py-2 text-right font-medium">P&amp;L</th>
                      </tr>
                    </thead>
                    <tbody>
                      {closedTrades.slice(0, 15).map(t => (
                        <tr key={t.id} className="border-b border-zinc-50 dark:border-zinc-800/60">
                          <td className="py-2 pr-2 text-zinc-500">{fmtTime(t.closed_at)}</td>
                          <td className="py-2 pr-2 font-semibold text-zinc-900 dark:text-zinc-50">{t.symbol}</td>
                          <td className="py-2 pr-2">{t.signal}</td>
                          <td className="py-2 pr-2 uppercase text-zinc-500">{t.mode}</td>
                          <td className="py-2 pr-2 text-right tabular-nums">{fmtInr(t.entry_price)}</td>
                          <td className="py-2 pr-2 text-right tabular-nums">{fmtInr(t.exit_price)}</td>
                          <td className={`py-2 text-right tabular-nums font-semibold ${pnlClass(t.pnl)}`}>{fmtInr(t.pnl)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Section>

            {/* Backtesting */}
            <Section title="Backtesting">
              {!data || data.strategies.length === 0 ? (
                <Empty>
                  No strategies yet. <Link href="/strategy" className="text-indigo-500 hover:text-indigo-700">Build one in Strategy Builder →</Link>
                </Empty>
              ) : (
                <>
                  <div className="grid gap-2 sm:grid-cols-4">
                    <select value={activeStrategy} onChange={e => setBtStrategy(e.target.value)}
                      className="rounded-lg border border-zinc-300 bg-white px-2 py-2 text-xs dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-100 sm:col-span-2">
                      {data.strategies.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
                    </select>
                    <input value={activeSymbol} onChange={e => setBtSymbol(e.target.value)} placeholder="Symbol e.g. RELIANCE"
                      className="rounded-lg border border-zinc-300 bg-white px-2 py-2 text-xs dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-100" />
                    <div className="flex gap-2">
                      <select value={btPeriod} onChange={e => setBtPeriod(e.target.value as '1y' | '2y' | '3y')}
                        className="rounded-lg border border-zinc-300 bg-white px-2 py-2 text-xs dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-100">
                        <option value="1y">1 year</option>
                        <option value="2y">2 years</option>
                        <option value="3y">3 years</option>
                      </select>
                      <button onClick={runBacktest} disabled={btRunning || !activeStrategy || !activeSymbol.trim()}
                        className="flex-1 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50">
                        {btRunning ? 'Running…' : 'Run'}
                      </button>
                    </div>
                  </div>

                  {btError && <p className="mt-3 text-xs text-red-500">{btError}</p>}

                  {btResult && (
                    <div className="mt-4 space-y-3">
                      <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
                        <Stat label="Trades" value={btResult.total_trades} />
                        <Stat label="Win rate" value={`${btResult.win_rate_pct.toFixed(1)}%`} />
                        <Stat label="Return" value={fmtPct(btResult.total_return_pct)} cls={pnlClass(btResult.total_return_pct)} />
                        <Stat label="Max drawdown" value={`${btResult.max_drawdown_pct.toFixed(2)}%`} cls="text-red-500" />
                        <Stat label="Sharpe" value={btResult.sharpe_ratio.toFixed(2)} />
                      </div>
                      <EquityChart points={btResult.equity_curve} />
                      {btResult.trades.length > 0 && (
                        <div className="overflow-x-auto">
                          <table className="w-full text-xs">
                            <thead>
                              <tr className="border-b border-zinc-100 text-left text-zinc-400 dark:border-zinc-800">
                                <th className="py-2 pr-2 font-medium">Entry date</th>
                                <th className="py-2 pr-2 font-medium">Exit date</th>
                                <th className="py-2 pr-2 font-medium">Signal</th>
                                <th className="py-2 pr-2 text-right font-medium">Entry</th>
                                <th className="py-2 pr-2 text-right font-medium">Exit</th>
                                <th className="py-2 text-right font-medium">P&amp;L %</th>
                              </tr>
                            </thead>
                            <tbody>
                              {btResult.trades.slice(-10).reverse().map((t, i) => (
                                <tr key={`${t.date_in}-${i}`} className="border-b border-zinc-50 dark:border-zinc-800/60">
                                  <td className="py-2 pr-2">{t.date_in}</td>
                                  <td className="py-2 pr-2">{t.date_out}</td>
                                  <td className="py-2 pr-2">{t.signal}</td>
                                  <td className="py-2 pr-2 text-right tabular-nums">{fmtInr(t.entry)}</td>
                                  <td className="py-2 pr-2 text-right tabular-nums">{fmtInr(t.exit)}</td>
                                  <td className={`py-2 text-right tabular-nums font-semibold ${pnlClass(t.pnl_pct)}`}>{fmtPct(t.pnl_pct)}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                  )}
                </>
              )}
            </Section>
          </div>

          {/* Right column: profile, agents, strategies, watchlist */}
          <div className="space-y-4">

            {/* Profile */}
            <Section title="Profile">
              {data?.user ? (
                <div className="space-y-3">
                  <div>
                    <p className="text-sm font-semibold text-zinc-900 dark:text-zinc-50">{data.user.full_name}</p>
                    <p className="text-xs text-zinc-400">{data.user.email}</p>
                    <p className="mt-1 text-[11px] text-zinc-500 uppercase">{data.user.role} · {data.user.subscription_tier}</p>
                  </div>
                  {summary && (
                    <div className="grid grid-cols-2 gap-2">
                      <Stat label="Total P&L" value={fmtInr(summary.total_pnl)} cls={pnlClass(summary.total_pnl)} />
                      <Stat label="Win rate" value={`${summary.win_rate}%`} />
                      <Stat label="Realized" value={fmtInr(summary.realized_pnl)} cls={pnlClass(summary.realized_pnl)} />
                      <Stat label="Unrealized" value={fmtInr(summary.unrealized_pnl)} cls={pnlClass(summary.unrealized_pnl)} />
                      <Stat label="Open" value={summary.open_positions} />
                      <Stat label="Closed" value={summary.closed_trades} />
                    </div>
                  )}
                </div>
              ) : (
                <Empty>{loading ? 'Loading profile…' : 'Profile unavailable.'}</Empty>
              )}
            </Section>

            {/* Agents */}
            <Section title="Agents" right={<span className="text-[11px] text-zinc-400">{liveAgents}/{agents.length} live</span>}>
              {agents.length === 0 ? (
                <Empty>{loading ? 'Loading agents…' : 'No agents reporting.'}</Empty>
              ) : (
                <ul className="space-y-2">
                  {agents.map(a => (
                    <li key={`${a.kind}-${a.name}`} className="flex items-center justify-between gap-2 rounded-lg bg-zinc-50 px-3 py-2 dark:bg-zinc-800/60">
                      <div className="min-w-0">
                        <p className="truncate text-xs font-semibold text-zinc-900 dark:text-zinc-50">{a.name}</p>
                        <p className="truncate text-[10px] text-zinc-400">{a.kind} · {a.detail}</p>
                      </div>
                      <span className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] font-bold ${AGENT_STYLE[a.status]}`}>{a.status}</span>
                    </li>
                  ))}
                </ul>
              )}
            </Section>

            {/* Strategies */}
            <Section title="Strategies" right={<Link href="/strategy" className="text-xs text-indigo-500 hover:text-indigo-700">Builder →</Link>}>
              {!data || data.strategies.length === 0 ? (
                <Empty>{loading ? 'Loading…' : 'No strategies yet.'}</Empty>
              ) : (
                <ul className="space-y-2">
                  {data.strategies.map(s => (
                    <li key={s.id} className="rounded-lg bg-zinc-50 px-3 py-2 dark:bg-zinc-800/60">
                      <div className="flex items-center justify-between">
                        <p className="text-xs font-semibold text-zinc-900 dark:text-zinc-50">{s.name}</p>
                        <span className={`text-[10px] font-bold ${s.is_active ? 'text-emerald-600 dark:text-emerald-400' : 'text-zinc-400'}`}>
                          {s.is_active ? 'ACTIVE' : 'PAUSED'}
                        </span>
                      </div>
                      <p className="text-[10px] text-zinc-400">{s.action} · {s.conditions.length} conditions</p>
                    </li>
                  ))}
                </ul>
              )}
            </Section>

            {/* Watchlist */}
            <Section title="Watchlist" right={<span className="text-[11px] text-zinc-400">{data?.watchlist.length ?? 0} symbols</span>}>
              <form onSubmit={addSymbol} className="mb-3 flex gap-2">
                <input value={newSymbol} onChange={e => setNewSymbol(e.target.value)} placeholder="Add symbol"
                  className="min-w-0 flex-1 rounded-lg border border-zinc-300 bg-white px-2 py-1.5 text-xs dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-100" />
                <button type="submit" className="rounded-lg bg-zinc-900 px-3 py-1.5 text-xs font-semibold text-white dark:bg-zinc-100 dark:text-zinc-900">Add</button>
              </form>
              {watchErr && <p className="mb-2 text-xs text-red-500">{watchErr}</p>}
              {!data || data.watchlist.length === 0 ? (
                <Empty>{loading ? 'Loading…' : 'Watchlist is empty.'}</Empty>
              ) : (
                <ul className="max-h-72 space-y-1 overflow-y-auto">
                  {data.watchlist.map(w => (
                    <li key={w.id} className="flex items-center justify-between rounded-md px-2 py-1.5 hover:bg-zinc-50 dark:hover:bg-zinc-800/60">
                      <Link href={`/trade?symbol=${encodeURIComponent(w.symbol)}`} className="text-xs font-semibold text-zinc-900 hover:text-indigo-600 dark:text-zinc-50">
                        {w.symbol}
                      </Link>
                      <button onClick={() => dropSymbol(w.symbol)} className="text-[11px] text-zinc-400 hover:text-red-500">Remove</button>
                    </li>
                  ))}
                </ul>
              )}
            </Section>
          </div>
        </div>

        <p className="mt-6 text-center text-[11px] text-zinc-400">Built daily after the close.</p>
      </main>
    </div>
  )
}
