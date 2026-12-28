'use client'

import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { readPageCache, writePageCache } from '@/lib/page-cache'
import { getResearchLtp } from '@/lib/api'
import { useRouter } from 'next/navigation'
import { NavBar } from '@/components/nav-bar'
import { RegimeTab, MtfTab, EarlyTab, WinRateTab, ModelsTab, MissedTab, QualityTab, AllocationTab, OptimizerTab } from '@/app/agentic-insights/agentic-insights-view'
import { MarketIntelPanel } from '@/app/market-intel/market-intel-view'
import { MarketSummaryPanel } from '@/components/market-summary-panel'
import { MtfTop3Panel } from '@/components/mtf-top3-panel'
import { EarlySweepPanel } from '@/components/early-sweep-panel'
import { BtstIntelPanel } from '@/app/btst-intel/btst-intel-view'
import { SwingIntelPanel } from '@/components/swing-intel-panel'
import { IntradayIntelPanel } from '@/components/intraday-intel-panel'
import { BreadthPanel } from '@/components/breadth-panel'
import { GlobalMarketsPanel } from '@/components/global-markets-panel'
import { SessionIntelPanel } from '@/components/session-intel-panel'
import { CatalystsPanel } from '@/components/catalysts-panel'
import { CandidatesPanel } from '@/app/agentic-candidates/agentic-candidates-view'
import { CallTrackerPanel } from '@/components/call-tracker-panel'
import { ExecutionQualityPanel } from '@/components/execution-quality-panel'
import { RealizedPnlChart } from '@/components/realized-pnl-chart'
import {
  AGENTIC_BANNER,
  agenticControl,
  agenticEvaluate,
  agenticScan,
  getAgenticActivity,
  getAgenticAccuracy,
  getAgenticEmails,
  getDailySummary,
  getAgentStatuses,
  type AgentStatus,
  getSavedCalls,
  type DailySummary,
  type SavedCall,
  getAgenticLedger,
  getAgenticOrders,
  getAgenticOverview,
  getMe,
  getAgenticPositions,
  getAgenticPredictions,
  getAgenticRisk,
  getAgenticScan,
  getAgenticTrades,
  type AgenticActivity,
  type AgenticEmail,
  type AgenticLedger,
  type AgenticOrder,
  type AgenticOverview,
  type AgenticPosition,
  type AgenticPrediction,
  type AgenticRiskEvent,
  type AgenticScan,
  type AgenticTrade,
} from '@/lib/api'

const CACHE_KEY = 'agentic_paper'
const REFRESH_MS = 30000

type CachedAgentic = {
  overview: AgenticOverview; positions: AgenticPosition[]; trades: AgenticTrade[]; orders: AgenticOrder[]
  ledger: AgenticLedger; predictions: AgenticPrediction[]; scan: AgenticScan; activity: AgenticActivity[]
  risk: AgenticRiskEvent[]; emails: AgenticEmail[]; accuracy: { evaluated: number; directional_accuracy: number | null; mae_return_pct: number | null } | null
}

type Tab =
  | 'overview' | 'positions' | 'orders' | 'trades' | 'ledger'
  | 'summary' | 'market' | 'mtf' | 'early' | 'btst' | 'swing' | 'intraday'
  | 'scanner' | 'predictions' | 'candidates'
  | 'execution' | 'tracker' | 'winrate' | 'missed' | 'quality' | 'allocation'
  | 'models' | 'optimizer'
  | 'activity' | 'risk' | 'emails' | 'history'

// Top-level groups; the active group's tabs show as a second row.
const GROUPS: { key: string; label: string; tabs: { key: Tab; label: string }[] }[] = [
  { key: 'overview', label: 'Overview', tabs: [{ key: 'overview', label: 'Overview' }] },
  { key: 'trading', label: 'Trading', tabs: [
    { key: 'positions', label: 'Open positions' }, { key: 'orders', label: 'Orders' },
    { key: 'execution', label: 'Execution quality' },
    { key: 'trades', label: 'Completed trades' }, { key: 'ledger', label: 'Portfolio ledger' },
  ] },
  { key: 'intel', label: 'Intelligence', tabs: [
    { key: 'summary', label: 'Market Summary' }, { key: 'market', label: 'Market' }, { key: 'mtf', label: 'Multi-timeframe' },
    { key: 'early', label: 'Early opportunity' }, { key: 'btst', label: 'BTST' },
    { key: 'swing', label: 'Swing' }, { key: 'intraday', label: 'Intraday' },
  ] },
  { key: 'scanner', label: 'Scanner', tabs: [
    { key: 'scanner', label: 'AI scanner' }, { key: 'candidates', label: 'Candidates & research' },
    { key: 'predictions', label: 'Predictions' },
  ] },
  { key: 'performance', label: 'Performance', tabs: [
    { key: 'tracker', label: 'Call tracker' }, { key: 'winrate', label: 'Win rate' }, { key: 'missed', label: 'Missed opportunities' },
    { key: 'quality', label: 'Decision quality' }, { key: 'allocation', label: 'Allocation' },
  ] },
  { key: 'models', label: 'Models', tabs: [{ key: 'models', label: 'Leaderboard' }] },
  { key: 'system', label: 'System', tabs: [
    { key: 'optimizer', label: 'Optimizer' }, { key: 'activity', label: 'Agent activity' },
    { key: 'risk', label: 'Risk events' }, { key: 'emails', label: 'Email history' }, { key: 'history', label: 'History' },
  ] },
]
const ALL_TABS: Tab[] = GROUPS.flatMap(g => g.tabs.map(t => t.key))

const money = (v: number | null | undefined) =>
  v === null || v === undefined ? '—' : `₹${v.toLocaleString('en-IN', { maximumFractionDigits: 2 })}`
const pctText = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(2)}%`)
const signed = (v: number | null | undefined) =>
  v === null || v === undefined ? 'text-zinc-500' : v > 0 ? 'text-emerald-600 dark:text-emerald-400' : v < 0 ? 'text-red-500' : 'text-zinc-500'

function Stat({ label, value, tone, onClick }: { label: string; value: string; tone?: string; onClick?: () => void }) {
  const cls = `rounded-xl border border-zinc-200 bg-white p-3 text-left dark:border-zinc-800 dark:bg-zinc-900 ${onClick ? 'cursor-pointer transition hover:border-indigo-400 hover:shadow-sm' : ''}`
  const body = (
    <>
      <p className="text-[10px] font-semibold uppercase tracking-wide text-zinc-400">{label}</p>
      <p className={`mt-1 font-mono text-base font-semibold ${tone ?? 'text-zinc-900 dark:text-zinc-50'}`}>{value}</p>
      {onClick && <p className="mt-0.5 text-[10px] text-indigo-500">open details</p>}
    </>
  )
  return onClick ? <button type="button" onClick={onClick} className={cls}>{body}</button> : <div className={cls}>{body}</div>
}

function nodeText(n: ReactNode): string {
  if (n === null || n === undefined || typeof n === 'boolean') return ''
  if (typeof n === 'string' || typeof n === 'number') return String(n)
  if (Array.isArray(n)) return n.map(nodeText).join(' ')
  if (typeof n === 'object' && 'props' in n) return nodeText((n as { props: { children?: ReactNode } }).props.children)
  return ''
}

// Numbers sort by value (₹, commas, % and signs ignored); everything else sorts as text.
function sortKeyOf(s: string): number | string {
  const cleaned = s.replace(/[₹,%+×\s]/g, '')
  const num = Number(cleaned)
  return cleaned !== '' && !Number.isNaN(num) ? num : s.toLowerCase()
}

function Table({ head, rows, empty = 'No records yet.', tradedCol, tradedSymbols, sideCol }: { head: string[]; rows: ReactNode[][]; empty?: string; tradedCol?: number; tradedSymbols?: Set<string>; sideCol?: number }) {
  const [sort, setSort] = useState<{ col: number; dir: 'asc' | 'desc' } | null>(null)
  if (rows.length === 0) return <p className="rounded-xl border border-dashed border-zinc-300 p-6 text-center text-sm text-zinc-500 dark:border-zinc-700">{empty}</p>
  const sideRank = (r: ReactNode[]) => {
    if (sideCol === undefined) return 0
    const side = nodeText(r[sideCol])
    return side === 'BUY' ? 0 : side === 'SELL' ? 1 : 2
  }
  const ordered = sort
    ? [...rows].sort((a, b) => {
        const va = sortKeyOf(nodeText(a[sort.col]))
        const vb = sortKeyOf(nodeText(b[sort.col]))
        const c = typeof va === 'number' && typeof vb === 'number' ? va - vb : String(va).localeCompare(String(vb))
        return sort.dir === 'asc' ? c : -c
      })
    : [...rows].sort((a, b) => sideRank(a) - sideRank(b))
  // Traded stocks always sit at the top; the chosen sort still orders rows within each group.
  const sideTint = (r: ReactNode[]) => {
    if (sideCol === undefined) return ''
    const side = nodeText(r[sideCol])
    return side === 'BUY' ? 'bg-emerald-50 dark:bg-emerald-950/30' : side === 'SELL' ? 'bg-red-50 dark:bg-red-950/30' : ''
  }
  const isTraded = (r: ReactNode[]) => tradedCol !== undefined && !!tradedSymbols?.has(nodeText(r[tradedCol]))
  const shown = tradedCol !== undefined ? [...ordered.filter(isTraded), ...ordered.filter(r => !isTraded(r))] : ordered
  function toggle(col: number) {
    setSort(prev => (prev?.col === col ? { col, dir: prev.dir === 'asc' ? 'desc' : 'asc' } : { col, dir: 'desc' }))
  }
  return (
    <div className="overflow-x-auto rounded-xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900">
      <table className="w-full text-xs">
        <thead>
          <tr className="border-b border-zinc-100 text-left text-[10px] uppercase tracking-wide text-zinc-400 dark:border-zinc-800">
            {head.map((h, i) => (
              <th key={h} className="px-3 py-2">
                <button onClick={() => toggle(i)} className="flex items-center gap-1 font-semibold uppercase hover:text-zinc-700 dark:hover:text-zinc-200">
                  {h}
                  <span aria-hidden>{sort?.col === i ? (sort.dir === 'asc' ? '▲' : '▼') : '↕'}</span>
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {shown.map((r, i) => (
            <tr key={i} className={`border-b border-zinc-50 dark:border-zinc-800/50 ${isTraded(r) ? 'bg-yellow-100 dark:bg-yellow-900/40' : sideTint(r)}`}>
              {r.map((c, j) => <td key={j} className="px-3 py-2 align-top">{c}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function istDay(offsetDays: number): string {
  const d = new Date(Date.now() - offsetDays * 86400000)
  return d.toLocaleDateString('en-CA', { timeZone: 'Asia/Kolkata' })
}

function HistoryPanel({ token }: { token: string }) {
  const [days, setDays] = useState<DailySummary[]>([])
  const [calls, setCalls] = useState<SavedCall[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!token) return
    setLoading(true)
    const dayList = Array.from({ length: 14 }, (_, i) => istDay(i))
    Promise.all([
      Promise.all(dayList.map(d => getDailySummary(token, d).catch(() => null))),
      getSavedCalls(token, 'ALL').catch(() => [] as SavedCall[]),
    ]).then(([sums, cl]) => {
      setDays(sums.filter((x): x is DailySummary => x !== null && x.text !== undefined))
      setCalls(cl)
    }).finally(() => setLoading(false))
  }, [token])

  return (
    <section className="space-y-6">
      <div>
        <h2 className="mb-2 text-sm font-semibold text-zinc-800 dark:text-zinc-200">Daily history (last 14 days, newest first)</h2>
        {loading && <p className="text-sm text-zinc-500">Loading history…</p>}
        {!loading && days.length === 0 && <p className="text-sm text-zinc-500">No history yet.</p>}
        <div className="space-y-3">
          {days.map(d => (
            <div key={d.date} className="rounded-xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
              <p className="mb-1 text-xs font-semibold text-zinc-500">{d.date} · {d.scans_completed} scan(s) · orders: {d.orders_placed.length ? d.orders_placed.join(', ') : 'none'}</p>
              <p className="whitespace-pre-line text-sm leading-relaxed text-zinc-800 dark:text-zinc-200">{d.text}</p>
            </div>
          ))}
        </div>
      </div>
      <div>
        <h2 className="mb-2 text-sm font-semibold text-zinc-800 dark:text-zinc-200">All saved calls</h2>
        <Table
          head={['Time', 'Symbol', 'Call', 'LTP at call', 'Expected price', 'Exp. return', 'AI score', 'Source', 'Why']}
          rows={calls.map(c => [
            new Date(c.time).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }),
            c.symbol,
            <span key="c" className={`rounded px-2 py-0.5 text-[11px] font-bold text-white ${c.side === 'BUY' ? 'bg-emerald-600' : 'bg-red-600'}`}>{c.side}</span>,
            c.ltp_at_call === null ? '—' : money(c.ltp_at_call),
            c.expected_price === null ? '—' : money(c.expected_price),
            pctText(c.expected_return_pct),
            c.ai_score ?? '—',
            c.source,
            <span key="w" className="text-zinc-500">{c.reason}</span>,
          ])}
          empty="No calls saved yet." />
      </div>
    </section>
  )
}

export default function AgenticPaperView() {
  const router = useRouter()
  const [token, setToken] = useState('')
  const [isAdmin, setIsAdmin] = useState(false)
  const [authChecked, setAuthChecked] = useState(false)
  const [tab, setTab] = useState<Tab>('overview')

  // Deep link: /agentic-paper?tab=winrate opens that tab (old Insights and Intelligence links use this).
  useEffect(() => {
    const wanted = new URLSearchParams(window.location.search).get('tab')
    if (wanted && (ALL_TABS as string[]).includes(wanted)) setTab(wanted as Tab)
  }, [])
  const [disabled, setDisabled] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [overview, setOverview] = useState<AgenticOverview | null>(null)
  const [positions, setPositions] = useState<AgenticPosition[]>([])
  const [trades, setTrades] = useState<AgenticTrade[]>([])
  const [orders, setOrders] = useState<AgenticOrder[]>([])
  const [ledger, setLedger] = useState<AgenticLedger | null>(null)
  const [predictions, setPredictions] = useState<AgenticPrediction[]>([])
  const [scan, setScan] = useState<AgenticScan>(null)
  const [activity, setActivity] = useState<AgenticActivity[]>([])
  const [risk, setRisk] = useState<AgenticRiskEvent[]>([])
  const [emails, setEmails] = useState<AgenticEmail[]>([])
  const [agents, setAgents] = useState<AgentStatus[]>([])
  const [ltp, setLtp] = useState<Record<string, { ltp: number; pct_change: number | null }>>({})
  const [accuracy, setAccuracy] = useState<{ evaluated: number; directional_accuracy: number | null } | null>(null)

  const loadAll = useCallback(async (t: string) => {
    setErr(null)
    try {
      const [ov, pos, tr, ord, led, pred, sc, act, rk, em, acc] = await Promise.all([
        getAgenticOverview(t), getAgenticPositions(t), getAgenticTrades(t), getAgenticOrders(t),
        getAgenticLedger(t), getAgenticPredictions(t), getAgenticScan(t), getAgenticActivity(t),
        getAgenticRisk(t), getAgenticEmails(t), getAgenticAccuracy(t),
      ])
      setOverview(ov); setPositions(pos); setTrades(tr); setOrders(ord); setLedger(led)
      setPredictions(pred); setScan(sc); setActivity(act); setRisk(rk); setEmails(em); setAccuracy(acc)
      getAgentStatuses(t).then(setAgents).catch(() => undefined)
      writePageCache(CACHE_KEY, { overview: ov, positions: pos, trades: tr, orders: ord, ledger: led, predictions: pred, scan: sc, activity: act, risk: rk, emails: em, accuracy: acc })
    } catch (e) {
      if (e instanceof Error && e.message.includes('disabled')) setDisabled(true)
      else setErr(e instanceof Error ? e.message : 'Failed to load agentic paper trading')
    }
  }, [])

  useEffect(() => {
    const t = localStorage.getItem('mts_token')
    if (!t) { router.replace('/login'); return }
    setToken(t)
    setAuthChecked(true)
    // Show the last-known data straight away; the fetch below replaces it when it returns.
    const cached = readPageCache<CachedAgentic>(CACHE_KEY)
    if (cached) {
      setOverview(cached.overview); setPositions(cached.positions); setTrades(cached.trades); setOrders(cached.orders)
      setLedger(cached.ledger); setPredictions(cached.predictions); setScan(cached.scan); setActivity(cached.activity)
      setRisk(cached.risk); setEmails(cached.emails); setAccuracy(cached.accuracy)
    }
    loadAll(t)
    getMe(t).then(u => setIsAdmin(u.role === 'admin')).catch(() => setIsAdmin(false))
  }, [router, loadAll])

  async function act(fn: () => Promise<unknown>) {
    setBusy(true); setErr(null)
    try { await fn(); await loadAll(token) } catch (e) { setErr(e instanceof Error ? e.message : 'Action failed') } finally { setBusy(false) }
  }

  // Live LTP for symbols shown on this page; refreshed every minute.
  const tableSymbols = [...new Set([...predictions.map(p => p.symbol), ...positions.map(p => p.symbol), ...orders.map(o => o.symbol)])].slice(0, 100).join(',')
  useEffect(() => {
    if (!token || !tableSymbols) return
    const fetchLtp = () => getResearchLtp(token, tableSymbols.split(',')).then(r => setLtp(r.prices)).catch(() => undefined)
    fetchLtp()
    const id = setInterval(fetchLtp, 60000)
    return () => clearInterval(id)
  }, [token, tableSymbols])

  // Refresh every 30 seconds while the page is open.
  useEffect(() => {
    if (!token) return
    const id = setInterval(() => loadAll(token), REFRESH_MS)
    return () => clearInterval(id)
  }, [token, loadAll])

  if (!authChecked) return null

  const pillCls = 'rounded-lg px-3 py-1.5 text-xs font-medium disabled:opacity-50'

  return (
    <div className="min-h-full bg-zinc-50 dark:bg-zinc-950">
      <NavBar active="Agentic Paper Trading" />
      <main className="mx-auto max-w-7xl space-y-5 px-4 py-8">
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <h1 className="text-lg font-semibold text-zinc-900 dark:text-zinc-50">Agentic Paper Trading</h1>
            <p className="text-xs text-zinc-400">Autonomous simulated trading on ₹1,00,000 virtual capital · NSE</p>
          </div>
          <button onClick={() => loadAll(token)} className={`${pillCls} ml-auto border border-zinc-200 bg-white text-zinc-700 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-200`}>Refresh</button>
        </div>

        <div className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-2 text-center text-sm font-bold tracking-wide text-amber-800 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-300">
          {AGENTIC_BANNER}
        </div>

        {disabled && (
          <p className="rounded-lg border border-zinc-200 bg-white p-4 text-sm text-zinc-600 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-300">
            Agentic paper trading is switched off on this server. An administrator enables it with the
            AGENTIC_PAPER_ENABLED setting. Nothing trades until then.
          </p>
        )}
        {err && <p className="text-sm text-red-500">{err}</p>}

        {!disabled && overview && (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <span className={`rounded px-2 py-1 text-xs font-semibold ${overview.emergency_stop ? 'bg-red-600 text-white' : overview.paused ? 'bg-amber-500 text-white' : 'bg-emerald-600 text-white'}`}>
                {overview.emergency_stop ? 'EMERGENCY STOP' : overview.paused ? 'PAUSED' : 'RUNNING'}
              </span>
              {overview.trading_window && (
                <span className={`rounded px-2 py-1 text-xs font-semibold ${overview.trading_window.status === 'OPEN' ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300' : 'bg-zinc-200 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300'}`}>
                  Trading window {overview.trading_window.status}
                  {overview.trading_window.status === 'CLOSED' && overview.trading_window.next_open
                    ? ` · opens ${new Date(overview.trading_window.next_open).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })} IST`
                    : ' · 09:15–15:30 IST'}
                </span>
              )}
              {isAdmin && (
                <>
                  <button disabled={busy || overview.paused} onClick={() => act(() => agenticControl(token, 'pause'))}
                    className={`${pillCls} bg-zinc-700 text-white`}>Pause</button>
                  <button disabled={busy || (!overview.paused && !overview.emergency_stop)} onClick={() => act(() => agenticControl(token, 'start'))}
                    className={`${pillCls} bg-emerald-600 text-white`}>Start</button>
                  <button disabled={busy || overview.emergency_stop} onClick={() => act(() => agenticControl(token, 'stop_all'))}
                    className={`${pillCls} bg-red-600 text-white`}>Stop</button>
                  <button disabled={busy} onClick={() => act(() => agenticScan(token))} className={`${pillCls} bg-indigo-600 text-white`}>Run scan now</button>
                  <button disabled={busy} onClick={() => act(() => agenticEvaluate(token))} className={`${pillCls} border border-zinc-200 bg-white text-zinc-700 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-200`}>Score outcomes</button>
                </>
              )}
            </div>

            <div className="flex flex-wrap gap-2">
              {GROUPS.map(g => {
                const active = g.tabs.some(t => t.key === tab)
                return (
                  <button key={g.key} onClick={() => setTab(g.tabs[0].key)}
                    className={`${pillCls} ${active ? 'bg-indigo-600 text-white' : 'border border-zinc-200 bg-white text-zinc-700 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-200'}`}>
                    {g.label}
                  </button>
                )
              })}
            </div>
            {(() => {
              const group = GROUPS.find(g => g.tabs.some(t => t.key === tab))
              if (!group || group.tabs.length < 2) return null
              return (
                <div className="flex flex-wrap gap-2 border-l-2 border-indigo-200 pl-3 dark:border-indigo-900">
                  {group.tabs.map(t => (
                    <button key={t.key} onClick={() => setTab(t.key)}
                      className={`${pillCls} ${tab === t.key ? 'bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900' : 'border border-zinc-200 bg-white text-zinc-700 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-200'}`}>
                      {t.label}
                    </button>
                  ))}
                </div>
              )
            })()}

            {tab === 'overview' && (
              <section className="space-y-4">
                <div className="flex justify-end">
                  <button type="button" onClick={() => setTab('winrate')} className="text-xs font-medium text-blue-600 hover:underline">
                    View win rate by strategy, exit and time of day →
                  </button>
                </div>
                <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                  <Stat label="Starting capital" value={money(overview.starting_capital)}  onClick={() => setTab('ledger')} />
                  <Stat label="Available cash" value={money(overview.available_cash)}  onClick={() => setTab('ledger')} />
                  <Stat label="Invested" value={money(overview.invested)}  onClick={() => setTab('positions')} />
                  <Stat label="Portfolio value" value={money(overview.equity)}  onClick={() => setTab('positions')} />
                  <Stat label="Realized P&L" value={money(overview.realized_pnl)} tone={signed(overview.realized_pnl)}  onClick={() => setTab('trades')} />
                  <Stat label="Today" value={money(overview.daily_pnl)} tone={signed(overview.daily_pnl)}  onClick={() => setTab('trades')} />
                  <Stat label="This week" value={money(overview.weekly_pnl)} tone={signed(overview.weekly_pnl)}  onClick={() => setTab('trades')} />
                  <Stat label="Open / closed" value={`${overview.open_positions} / ${overview.closed_trades}`}  onClick={() => setTab('positions')} />
                  <Stat label="Win rate" value={overview.win_rate === null ? '—' : `${overview.win_rate}%`}  onClick={() => setTab('trades')} />
                  <Stat label="Directional accuracy" value={accuracy?.directional_accuracy == null ? '—' : `${(accuracy.directional_accuracy * 100).toFixed(1)}%`}  onClick={() => setTab('predictions')} />
                  <Stat label="Predictions scored" value={String(accuracy?.evaluated ?? 0)}  onClick={() => setTab('predictions')} />
                  <Stat label="Ledger" value={ledger?.reconciles ? 'Reconciled' : 'MISMATCH'} tone={ledger?.reconciles ? 'text-emerald-600' : 'text-red-500'}  onClick={() => setTab('ledger')} />
                </div>
                <RealizedPnlChart trades={trades} />
              </section>
            )}

            {tab === 'scanner' && (
              <section className="space-y-3">
                {!scan ? <p className="text-sm text-zinc-500">No scan has run yet. Run one from the controls above.</p> : (
                  <>
                    <p className="text-xs text-zinc-500">Run {scan.status} · universe {scan.universe_size} · {new Date(scan.started_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })}</p>
                    {scan.error && <p className="text-xs text-red-500">{scan.error}</p>}
                    {scan.summary && (
                      <>
                        <p className="text-xs text-zinc-500">{scan.summary.data_note}</p>
                        <div className="grid gap-3 md:grid-cols-2">
                          <Table head={['Top bullish', 'AI score']} rows={(scan.summary.top_bullish ?? []).map(r => [r.symbol, r.score])} />
                          <Table head={['Top bearish', 'AI score']} rows={(scan.summary.top_bearish ?? []).map(r => [r.symbol, r.score])} />
                        </div>
                        <Table head={['Horizon screen', 'Symbols']}
                          rows={Object.entries(scan.summary.horizon_screens ?? {}).map(([k, v]) => [k, v.join(', ') || '—'])} />
                      </>
                    )}
                  </>
                )}
              </section>
            )}

            {tab === 'predictions' && (
              <Table sideCol={6} tradedCol={1} tradedSymbols={new Set(orders.filter(o => o.status === 'FILLED' || o.status === 'PARTIAL').map(o => o.symbol))}
                head={['Time', 'Symbol', 'LTP', 'Expected price', 'Exp. return', 'Horizon', 'Decision', 'AI score', 'P(up)', 'P(down)', 'Model', 'Why']}
                rows={predictions.map(p => [
                  new Date(p.predicted_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }), p.symbol,
                  ltp[p.symbol] ? <span key="l" className="font-mono">{money(ltp[p.symbol].ltp)} <span className={`text-[10px] ${signed(ltp[p.symbol].pct_change)}`}>{pctText(ltp[p.symbol].pct_change)}</span></span> : '—',
                  money(p.predicted_price), pctText(p.expected_return_pct), p.horizon, p.decision, p.ai_score,
                  p.prob_up ?? '—', p.prob_down ?? '—', p.model_version ?? 'none',
                  <span key="w" className="text-zinc-500">{p.explanation}</span>,
                ])} empty="No predictions yet. Predictions are stored permanently and never overwritten." />
            )}

            {tab === 'positions' && (
              <Table head={['Symbol', 'Side', 'Strategy', 'Qty', 'Avg entry', 'LTP', 'Unrealized P&L', 'Stop', 'Target 1', 'Target 2', 'T1 hit', 'Invested', 'Opened']}
                rows={positions.map(p => {
                  const live = ltp[p.symbol]?.ltp
                  const unreal = live !== undefined && p.avg_entry !== null
                    ? (p.side === 'BUY' ? live - p.avg_entry : p.avg_entry - live) * p.quantity : null
                  return [p.symbol, p.side, p.strategy, p.quantity, money(p.avg_entry), money(live ?? null),
                    <span key="u" className={signed(unreal)}>{money(unreal)}</span>, money(p.stop_loss),
                    money(p.target1), money(p.target2), p.target1_hit ? 'Yes' : 'No', money(p.invested),
                    new Date(p.opened_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })]
                })}
                empty="No open paper positions." />
            )}

            {tab === 'trades' && (
              <Table head={['Closed', 'Symbol', 'Strategy', 'Qty', 'Entry', 'Exit', 'Reason', 'Gross', 'Fees', 'Net']}
                rows={trades.map(t => [new Date(t.closed_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }), t.symbol, t.strategy, t.quantity,
                  money(t.entry_price), money(t.exit_price), t.exit_reason, money(t.gross_pnl), money(t.fees),
                  <span key="n" className={signed(t.net_pnl)}>{money(t.net_pnl)}</span>])}
                empty="No completed trades yet." />
            )}

            {tab === 'orders' && (
              <Table head={['Time', 'Symbol', 'Side', 'Type', 'Status', 'Req. qty', 'Filled', 'Price', 'LTP', 'Fees', 'Reason']}
                rows={orders.map(o => [new Date(o.created_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }), o.symbol, o.side, o.order_type,
                  o.status, o.requested_quantity, o.filled_quantity, money(o.executed_price ?? o.requested_price),
                  ltp[o.symbol] ? <span key="l" className="font-mono">{money(ltp[o.symbol].ltp)} <span className={`text-[10px] ${signed(ltp[o.symbol].pct_change)}`}>{pctText(ltp[o.symbol].pct_change)}</span></span> : '—',
                  money(o.fees), o.reason ?? '—'])} />
            )}

            {tab === 'ledger' && ledger && (
              <section className="space-y-3">
                <p className={`text-sm font-semibold ${ledger.reconciles ? 'text-emerald-600' : 'text-red-500'}`}>
                  {ledger.reconciles ? 'Ledger reconciles with cash and positions.' : `Mismatch: ${ledger.issues.join('; ')}`}
                </p>
                <Table head={['Time', 'Kind', 'Symbol', 'Qty', 'Cash effect', 'Reference']}
                  rows={ledger.entries.map(e => [new Date(e.created_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }), e.kind, e.symbol ?? '—',
                    e.quantity, money(e.cash_delta), e.ref])} />
              </section>
            )}

            {tab === 'activity' && (
              <Table head={['Time', 'Agent', 'Action', 'Symbol', 'Detail']}
                rows={activity.map(a => [new Date(a.created_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }), a.agent, a.action, a.symbol ?? '—',
                  <span key="d" className="font-mono text-[10px] text-zinc-500">{a.detail ? JSON.stringify(a.detail) : '—'}</span>])} />
            )}

            {tab === 'risk' && (
              <Table head={['Time', 'Code', 'Symbol', 'Message']}
                rows={risk.map(r => [new Date(r.created_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }), r.code, r.symbol ?? '—', r.message])}
                empty="No risk events. The Risk Agent has not vetoed anything." />
            )}

            {tab === 'overview' && (
              <section className="mb-4 space-y-2">
                <h2 className="text-sm font-semibold text-zinc-800 dark:text-zinc-200">Agents</h2>
                <Table
                  head={['Agent', 'Schedule', 'Last run', 'Status', 'Detail']}
                  rows={agents.map(a => [
                    a.label, a.schedule,
                    a.last_run ? new Date(a.last_run).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }) : '—',
                    <span key="s" className={`rounded px-2 py-0.5 text-[11px] font-bold ${
                      a.status === 'OK' ? 'bg-emerald-600 text-white' : a.status === 'FAILED' ? 'bg-red-600 text-white'
                      : a.status === 'SKIPPED' ? 'bg-zinc-300 text-zinc-800 dark:bg-zinc-700 dark:text-zinc-100' : 'bg-zinc-100 text-zinc-500'}`}>{a.status}</span>,
                    <span key="d" className="text-zinc-500">{a.detail ?? '—'}</span>,
                  ])}
                  empty="No agents registered." />
              </section>
            )}

            {tab === 'summary' && (
              <section className="space-y-4">
                <MarketSummaryPanel token={token} />
              </section>
            )}

            {tab === 'market' && (
              <section className="space-y-4">
                <RegimeTab token={token} />
                <MarketIntelPanel token={token} />
                <BreadthPanel token={token} />
                <GlobalMarketsPanel token={token} />
                <SessionIntelPanel token={token} />
                <CatalystsPanel token={token} />
              </section>
            )}
            {tab === 'mtf' && (
              <section className="space-y-4">
                <MtfTop3Panel token={token} />
                <MtfTab token={token} />
              </section>
            )}
            {tab === 'early' && (
              <section className="space-y-4">
                <EarlySweepPanel token={token} />
                <EarlyTab token={token} />
              </section>
            )}
            {tab === 'btst' && <BtstIntelPanel token={token} />}
            {tab === 'swing' && <SwingIntelPanel token={token} />}
            {tab === 'intraday' && <IntradayIntelPanel token={token} />}
            {tab === 'tracker' && <CallTrackerPanel token={token} />}
            {tab === 'execution' && <ExecutionQualityPanel token={token} />}
            {tab === 'winrate' && <WinRateTab token={token} />}
            {tab === 'missed' && <MissedTab token={token} />}
            {tab === 'quality' && <QualityTab token={token} />}
            {tab === 'allocation' && <AllocationTab token={token} />}
            {tab === 'models' && <ModelsTab token={token} isAdmin={isAdmin} />}
            {tab === 'optimizer' && <OptimizerTab token={token} isAdmin={isAdmin} />}
            {tab === 'candidates' && <CandidatesPanel />}
            {tab === 'history' && <HistoryPanel token={token} />}

            {tab === 'emails' && (
              <Table head={['Time', 'Category', 'Subject', 'Status', 'Attempts', 'Error']}
                rows={emails.map(e => [new Date(e.created_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }), e.category, e.subject, e.status,
                  e.attempts, e.last_error ?? '—'])} empty="No emails queued yet." />
            )}
          </>
        )}
      </main>
    </div>
  )
}
