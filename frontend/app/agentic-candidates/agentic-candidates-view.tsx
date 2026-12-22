'use client'

import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { readPageCache, writePageCache } from '@/lib/page-cache'
import { useRouter } from 'next/navigation'
import { NavBar } from '@/components/nav-bar'
import {
  getMe,
  getResearchJob,
  getResearchLtp,
  getSavedCalls,
  getDailySummary,
  type DailySummary,
  getAgenticOrders,
  type SavedCall,
  getResearchLatest,
  getResearchStock,
  getTargetTracker,
  startResearch,
  type ResearchCandidate,
  type ResearchHorizon,
  type ResearchPrediction,
  type ResearchStock,
  type ResearchSummary,
  type TargetTracker,
} from '@/lib/api'

const num = (v: number | null | undefined, d = 2) =>
  v === null || v === undefined || Number.isNaN(v) ? '—' : v.toLocaleString('en-IN', { maximumFractionDigits: d, minimumFractionDigits: d })
const pct = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(2)}%`)
const tone = (v: number | null | undefined) => (v === null || v === undefined || v === 0 ? 'text-zinc-500' : v > 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-500')

function Card({ label, value, sub, subCls }: { label: string; value: string; sub?: string; subCls?: string }) {
  return (
    <div className="rounded-xl border border-zinc-200 bg-white p-3 dark:border-zinc-800 dark:bg-zinc-900">
      <p className="text-[10px] font-semibold uppercase tracking-wide text-zinc-400">{label}</p>
      <p className="mt-1 font-mono text-base font-semibold text-zinc-900 dark:text-zinc-50">{value}</p>
      {sub && <p className={`mt-0.5 font-mono text-xs ${subCls ?? 'text-zinc-500'}`}>{sub}</p>}
    </div>
  )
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

function HorizonCell({ h }: { h: ResearchHorizon | null | undefined }) {
  if (!h) return <span className="text-zinc-400">—</span>
  return (
    <div>
      <p className="font-mono font-semibold">₹{num(h.predicted_price)} <span className={`text-[11px] ${tone(h.expected_return_pct)}`}>{pct(h.expected_return_pct)}</span></p>
      <p className="font-mono text-[10px] text-zinc-500">₹{num(h.interval_low_price, 0)}–₹{num(h.interval_high_price, 0)} · P↑ {(h.prob_up * 100).toFixed(0)}%</p>
    </div>
  )
}

function Mood({ mood }: { mood: Record<string, unknown> }) {
  const live = mood.live_benchmark as { last?: number; percChange?: number } | null | undefined
  const bank = (mood.key_benchmarks as { name: string; last: number; percChange: number }[] | undefined)?.find(b => b.name === 'Nifty Bank')
  const vix = mood.india_vix as { level?: number; change_1d_pct?: number; direction_1w?: string } | undefined
  const breadth = mood.stock_breadth as { up_pct?: number; up?: number; down?: number; reading?: string } | undefined
  const val = mood.valuation_nifty50 as { pe?: number; pe_percentile_2y?: number } | undefined
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
      <Card label="Nifty 50" value={num(live?.last)} sub={pct(live?.percChange)} subCls={tone(live?.percChange)} />
      <Card label="Nifty Bank" value={num(bank?.last)} sub={pct(bank?.percChange)} subCls={tone(bank?.percChange)} />
      <Card label="India VIX" value={num(vix?.level)} sub={`${pct(vix?.change_1d_pct)} · ${vix?.direction_1w ?? '—'} 1W`} />
      <Card label="Stock breadth" value={breadth?.up_pct !== undefined ? `${breadth.up_pct.toFixed(1)}% up` : '—'} sub={breadth ? `${breadth.up} up · ${breadth.down} down · ${breadth.reading}` : undefined} />
      <Card label="Nifty P/E" value={num(val?.pe, 1)} sub={val?.pe_percentile_2y !== undefined ? `${Math.round(val.pe_percentile_2y ?? 0)}th pct (2Y)` : undefined} />
    </div>
  )
}

function StockPanel({ token, symbol, pred, live, onClose }: { token: string; symbol: string; pred?: ResearchPrediction; live?: { ltp: number; pct_change: number | null }; onClose: () => void }) {
  const [data, setData] = useState<ResearchStock | null>(null)
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => {
    getResearchStock(token, symbol).then(setData).catch(e => setErr(e instanceof Error ? e.message : 'Failed'))
  }, [token, symbol])
  return (
    <section className="space-y-3 rounded-xl border border-indigo-200 bg-white p-4 dark:border-indigo-900 dark:bg-zinc-900">
      <div className="flex items-center gap-3">
        <h2 className="text-sm font-semibold text-zinc-900 dark:text-zinc-50">{symbol}</h2>
        {live && <span className="font-mono text-xs">LTP ₹{num(live.ltp)} <span className={tone(live.pct_change)}>{pct(live.pct_change)}</span></span>}
        <button onClick={onClose} className="ml-auto rounded px-2 py-1 text-xs text-zinc-500 hover:bg-zinc-100 dark:hover:bg-zinc-800">Close</button>
      </div>
      {err && <p className="text-xs text-red-500">{err}</p>}
      {pred && (
        <div className="grid gap-3 md:grid-cols-3">
          <div className="rounded-lg bg-zinc-50 p-3 text-xs dark:bg-zinc-800/60"><p className="text-zinc-500">Next session</p><HorizonCell h={pred.daily} /></div>
          <div className="rounded-lg bg-zinc-50 p-3 text-xs dark:bg-zinc-800/60"><p className="text-zinc-500">Week (5 sessions)</p><HorizonCell h={pred.weekly} /></div>
          <div className="rounded-lg bg-zinc-50 p-3 text-xs dark:bg-zinc-800/60"><p className="text-zinc-500">Month (20 sessions)</p><HorizonCell h={pred.monthly} /></div>
        </div>
      )}
      {data && (
        <>
          <p className="text-xs text-zinc-500">ATR14 {num(data.atr14)} · RSI14 {num(data.rsi14, 1)}</p>
          <Table head={['Date', 'Open', 'High', 'Low', 'Close', 'Volume']}
            rows={[...data.bars].reverse().slice(0, 20).map(b => [b.date, num(b.open), num(b.high), num(b.low), num(b.close), b.volume.toLocaleString('en-IN')])}
            empty="No history yet. Run research to sync prices." />
        </>
      )}
    </section>
  )
}

const CACHE_KEY = 'candidates_research'
const REFRESH_MS = 30000

type SortKey = 'symbol' | 'ltp' | 'score' | 'daily' | 'weekly' | 'monthly' | 'atr' | 'rsi'

function sortForecasts(
  preds: ResearchPrediction[],
  ltp: Record<string, { ltp: number }>,
  sort: { key: SortKey; dir: 'asc' | 'desc' },
): ResearchPrediction[] {
  const value = (p: ResearchPrediction): number | string => {
    switch (sort.key) {
      case 'symbol': return p.symbol
      case 'ltp': return ltp[p.symbol]?.ltp ?? p.reference_price
      case 'score': return p.ai_score ?? Number.NEGATIVE_INFINITY
      case 'daily': return p.daily?.expected_return_pct ?? Number.NEGATIVE_INFINITY
      case 'weekly': return p.weekly?.expected_return_pct ?? Number.NEGATIVE_INFINITY
      case 'monthly': return p.monthly?.expected_return_pct ?? Number.NEGATIVE_INFINITY
      case 'atr': return p.atr_pct ?? Number.NEGATIVE_INFINITY
      case 'rsi': return p.rsi14 ?? Number.NEGATIVE_INFINITY
    }
  }
  const sign = sort.dir === 'asc' ? 1 : -1
  return [...preds].sort((a, b) => {
    const va = value(a), vb = value(b)
    if (typeof va === 'string' && typeof vb === 'string') return sign * va.localeCompare(vb)
    return sign * ((va as number) - (vb as number))
  })
}

function ForecastTable({
  rows, ltp, sort, onSort, onPick, traded,
}: {
  rows: ResearchPrediction[]
  ltp: Record<string, { ltp: number; pct_change: number | null }>
  sort: { key: SortKey; dir: 'asc' | 'desc' }
  onSort: (k: SortKey) => void
  onPick: (s: string) => void
  traded?: Set<string>
}) {
  if (rows.length === 0) return <p className="rounded-xl border border-dashed border-zinc-300 p-6 text-center text-sm text-zinc-500 dark:border-zinc-700">No forecasts yet. Run research after history is synced.</p>
  const cols: { key: SortKey; label: string }[] = [
    { key: 'symbol', label: 'Symbol' }, { key: 'ltp', label: 'LTP' }, { key: 'score', label: 'AI score' }, { key: 'daily', label: 'Next session' },
    { key: 'weekly', label: 'Week' }, { key: 'monthly', label: 'Month' }, { key: 'atr', label: 'ATR%' }, { key: 'rsi', label: 'RSI' },
  ]
  return (
    <div className="overflow-x-auto rounded-xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900">
      <table className="w-full text-xs">
        <thead>
          <tr className="border-b border-zinc-100 text-left text-[10px] uppercase tracking-wide text-zinc-400 dark:border-zinc-800">
            {cols.map(c => (
              <th key={c.key} className="px-3 py-2">
                <button onClick={() => onSort(c.key)} className="flex items-center gap-1 font-semibold uppercase hover:text-zinc-700 dark:hover:text-zinc-200">
                  {c.label}
                  <span aria-hidden>{sort.key === c.key ? (sort.dir === 'asc' ? '▲' : '▼') : '↕'}</span>
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(p => {
            const live = ltp[p.symbol]
            return (
              <tr key={p.symbol} className={`border-b border-zinc-50 dark:border-zinc-800/50 ${traded?.has(p.symbol) ? 'bg-yellow-100 dark:bg-yellow-900/40' : p.ai_side === 'BUY' ? 'bg-emerald-50 dark:bg-emerald-950/30' : p.ai_side === 'SELL' ? 'bg-red-50 dark:bg-red-950/30' : ''}`}>
                <td className="px-3 py-2">
                  <button className="font-semibold text-indigo-600 hover:underline" onClick={() => onPick(p.symbol)}>{p.symbol}</button>
                </td>
                <td className="px-3 py-2 font-mono">
                  {live ? (
                    <>₹{num(live.ltp)} <span className={`text-[11px] ${tone(live.pct_change)}`}>{pct(live.pct_change)}</span></>
                  ) : (
                    <span className="text-zinc-400">₹{num(p.reference_price)} <span className="text-[10px]">(last close)</span></span>
                  )}
                </td>
                <td className="px-3 py-2">
                  {p.ai_score === null || p.ai_score === undefined ? (
                    <span className="text-zinc-400">—</span>
                  ) : (
                    <span title={p.ai_band ?? ''}>
                      <span className="font-mono font-semibold">{p.ai_score}</span>{' '}
                      <span className={`text-[10px] ${p.ai_side === 'SELL' ? 'text-red-500' : 'text-emerald-600 dark:text-emerald-400'}`}>{p.ai_side}</span>
                    </span>
                  )}
                </td>
                <td className="px-3 py-2"><HorizonCell h={p.daily} /></td>
                <td className="px-3 py-2"><HorizonCell h={p.weekly} /></td>
                <td className="px-3 py-2"><HorizonCell h={p.monthly} /></td>
                <td className="px-3 py-2">{p.atr_pct === null ? '—' : `${p.atr_pct}%`}</td>
                <td className="px-3 py-2">{num(p.rsi14, 1)}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export default function CandidatesView() {
  const router = useRouter()
  const [token, setToken] = useState('')
  const [isAdmin, setIsAdmin] = useState(false)
  const [authChecked, setAuthChecked] = useState(false)
  const [summary, setSummary] = useState<ResearchSummary>(null)
  const [calls, setCalls] = useState<SavedCall[]>([])
  const [dayText, setDayText] = useState('')
  const [daySummary, setDaySummary] = useState<DailySummary | null>(null)
  const [tradedSymbols, setTradedSymbols] = useState<Set<string>>(new Set())
  const [callFilter, setCallFilter] = useState<'ALL' | 'BUY' | 'SELL'>('ALL')
  const [tracker, setTracker] = useState<TargetTracker | null>(null)
  const [job, setJob] = useState<string>('')
  const [err, setErr] = useState<string | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [ltp, setLtp] = useState<Record<string, { ltp: number; pct_change: number | null; as_of: string | null }>>({})
  const [sort, setSort] = useState<{ key: SortKey; dir: 'asc' | 'desc' }>({ key: 'monthly', dir: 'desc' })
  const [sortTouched, setSortTouched] = useState(false)
  const forecastRows = useMemo(() => {
    const rows = sortForecasts(summary?.predictions ?? [], ltp, sort)
    if (sortTouched) return rows
    // Default view: BUY first, then SELL, then WAIT. A header click switches to that column.
    const rank = (p: ResearchPrediction) => (p.ai_side === 'BUY' ? 0 : p.ai_side === 'SELL' ? 1 : 2)
    return [...rows].sort((a, b) => rank(a) - rank(b))
  }, [summary, ltp, sort, sortTouched])

  const load = useCallback(async (t: string) => {
    setErr(null)
    try {
      const [s, tr, cl, ord] = await Promise.all([
        getResearchLatest(t), getTargetTracker(t), getSavedCalls(t, 'ALL'), getAgenticOrders(t).catch(() => []),
      ])
      setSummary(s); setTracker(tr); setCalls(cl)
      getDailySummary(t, dayText || undefined).then(setDaySummary).catch(() => undefined)
      setTradedSymbols(new Set(ord.filter(o => o.status === 'FILLED' || o.status === 'PARTIAL').map(o => o.symbol)))
      writePageCache(CACHE_KEY, { summary: s, tracker: tr })
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Failed to load research')
    }
  }, [])

  useEffect(() => {
    const t = localStorage.getItem('mts_token')
    if (!t) { router.replace('/login'); return }
    setToken(t)
    setAuthChecked(true)
    // Show the last-known research straight away; the fetch below replaces it when it returns.
    const cached = readPageCache<{ summary: ResearchSummary; tracker: TargetTracker | null }>(CACHE_KEY)
    if (cached) { setSummary(cached.summary); setTracker(cached.tracker) }
    load(t)
    getMe(t).then(u => setIsAdmin(u.role === 'admin')).catch(() => setIsAdmin(false))
  }, [router, load])

  // Refresh the research and tracker data every 30 seconds while the page is open.
  useEffect(() => {
    if (!token) return
    const id = setInterval(() => load(token), REFRESH_MS)
    return () => clearInterval(id)
  }, [token, load])

  // Live LTP for the symbols in the forecast table; refreshed every minute.
  const forecastSymbols = (summary?.predictions ?? []).map(p => p.symbol).join(',')
  useEffect(() => {
    if (!token || !forecastSymbols) return
    const symbols = forecastSymbols.split(',').slice(0, 100)
    const fetchLtp = () => getResearchLtp(token, symbols).then(r => setLtp(r.prices)).catch(() => undefined)
    fetchLtp()
    const id = setInterval(fetchLtp, 60000)
    return () => clearInterval(id)
  }, [token, forecastSymbols])

  // Poll a running research job until it finishes, then reload the results.
  useEffect(() => {
    if (!job || !token) return
    const id = setTimeout(async () => {
      try {
        const j = await getResearchJob(token, job)
        if (j.status === 'RUNNING') setJob(job)
        else {
          setJob('')
          if (j.status === 'FAILED') setErr(`Research failed: ${j.error ?? 'unknown error'}`)
          await load(token)
        }
      } catch (e) {
        setErr(e instanceof Error ? e.message : 'Lost track of the job')
        setJob('')
      }
    }, 5000)
    return () => clearTimeout(id)
  }, [job, token, load])

  async function run() {
    setErr(null)
    try {
      const r = await startResearch(token)
      setJob(r.job_id)
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Could not start research')
    }
  }

  if (!authChecked) return null

  const preds = new Map((summary?.predictions ?? []).map(p => [p.symbol, p]))

  function toggleSort(key: SortKey) {
    setSortTouched(true)
    setSort(prev => (prev.key === key ? { key, dir: prev.dir === 'asc' ? 'desc' : 'asc' } : { key, dir: key === 'symbol' ? 'asc' : 'desc' }))
  }

  return (
    <div className="min-h-full bg-zinc-50 dark:bg-zinc-950">
      <NavBar active="Candidates & Research" />
      <main className="mx-auto max-w-7xl space-y-6 px-4 py-8">
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <h1 className="text-lg font-semibold text-zinc-900 dark:text-zinc-50">Candidates &amp; Research</h1>
            <p className="text-xs text-zinc-400">
              {summary ? `Prices as of ${summary.as_of ?? '—'} · ${summary.analyzed} of ${summary.universe_size} stocks analysed · updated ${summary.finished_at ? new Date(summary.finished_at).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }) : '—'}` : 'No research run yet'}
            </p>
          </div>
          {isAdmin && (
            <button onClick={run} disabled={!!job}
              className="ml-auto rounded-lg bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50">
              {job ? 'Research running…' : 'Run research now'}
            </button>
          )}
        </div>

        <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300">
          Research and paper trading only. Forecasts are model estimates with intervals, not promises. The 1–3% daily
          figure is a target the tracker measures against, not a result the system can guarantee. Price data comes from NSE and is for personal, non-commercial use.
        </p>

        {err && <p className="text-sm text-red-500">{err}</p>}
        {job && <p className="text-xs text-zinc-500">Research job running: syncing history, training three models, then analyzing. This takes several minutes; the page updates when it finishes.</p>}

        {summary && <Mood mood={summary.mood} />}

        {summary && Object.keys(summary.models).length > 0 && (
          <p className="text-xs text-zinc-500">
            Models: {Object.entries(summary.models).map(([h, m]) => `${h} ${m.error ? `(${m.error})` : `accuracy ${(Number(m.metrics?.directional_accuracy ?? 0) * 100).toFixed(1)}%`}`).join(' · ')}
          </p>
        )}

        <section className="space-y-3">
          <h2 className="text-sm font-semibold text-zinc-800 dark:text-zinc-200">Candidates for the next session (today or tomorrow)</h2>
          <Table
            head={['Symbol', 'LTP', 'Side', 'Score', 'Prob', 'Predicted', 'Entry', 'Stop', 'Target 1', 'Target 2', 'R:R', 'Why']}
            rows={(summary?.candidates_next_session ?? []).map((c: ResearchCandidate) => [
              <button key="s" className="font-semibold text-indigo-600 hover:underline" onClick={() => setSelected(c.symbol)}>{c.symbol}</button>,
              ltp[c.symbol] ? <span key="l" className="font-mono">₹{num(ltp[c.symbol].ltp)} <span className={`text-[10px] ${tone(ltp[c.symbol].pct_change)}`}>{pct(ltp[c.symbol].pct_change)}</span></span> : <span key="l" className="text-zinc-400">—</span>,
              <span key="d" className={`rounded px-1.5 py-0.5 font-semibold ${c.side === 'BUY' ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300' : 'bg-red-100 text-red-700 dark:bg-red-950/60 dark:text-red-300'}`}>{c.side}</span>,
              `${c.score} · ${c.band.replace(/_/g, ' ').toLowerCase()}`,
              `${(c.probability * 100).toFixed(0)}%`,
              `₹${num(c.predicted_price)} (${pct(c.expected_return_pct)})`,
              `₹${num(c.entry)}`, `₹${num(c.stop_loss)}`, `₹${num(c.target1)}`, `₹${num(c.target2)}`,
              num(c.risk_reward, 1),
              <span key="w" className="text-zinc-500">{c.reason}</span>,
            ])}
            empty="No candidate passed the score, probability and trend rules. That is a valid outcome: the agent does not force trades."
            tradedCol={0} tradedSymbols={tradedSymbols} />
        </section>

        <section className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-semibold text-zinc-800 dark:text-zinc-200">Daily summary</h2>
            <input type="date" value={dayText} onChange={e => { setDayText(e.target.value); getDailySummary(token, e.target.value || undefined).then(setDaySummary).catch(() => undefined) }}
              className="ml-auto rounded-lg border border-zinc-200 bg-white px-2 py-1 text-xs dark:border-zinc-700 dark:bg-zinc-800" />
          </div>
          {daySummary ? (
            <div className="rounded-xl border border-zinc-200 bg-white p-4 text-sm leading-relaxed whitespace-pre-line text-zinc-800 dark:border-zinc-800 dark:bg-zinc-900 dark:text-zinc-200">
              {daySummary.text}
            </div>
          ) : <p className="text-sm text-zinc-500">No summary for this day.</p>}
        </section>

        <section className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-sm font-semibold text-zinc-800 dark:text-zinc-200">Saved calls</h2>
            <div className="ml-auto flex gap-2">
              {(['ALL', 'BUY', 'SELL'] as const).map(f => (
                <button key={f} onClick={() => setCallFilter(f)}
                  className={`rounded-lg px-3 py-1 text-xs font-semibold ${callFilter === f ? (f === 'BUY' ? 'bg-emerald-600 text-white' : f === 'SELL' ? 'bg-red-600 text-white' : 'bg-indigo-600 text-white') : 'border border-zinc-200 bg-white text-zinc-700 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-200'}`}>
                  {f}
                </button>
              ))}
            </div>
          </div>
          <Table
            head={['Time', 'Symbol', 'Call', 'LTP at call', 'Expected price', 'Exp. return', 'AI score', 'Source', 'Stop', 'Target 1', 'Why']}
            rows={calls.filter(c => callFilter === 'ALL' || c.side === callFilter).map(c => [
              new Date(c.time).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' }),
              c.symbol,
              <span key="c" className={`rounded px-2 py-0.5 text-[11px] font-bold text-white ${c.side === 'BUY' ? 'bg-emerald-600' : 'bg-red-600'}`}>{c.side}</span>,
              c.ltp_at_call === null ? '—' : `₹${num(c.ltp_at_call)}`,
              c.expected_price === null ? '—' : `₹${num(c.expected_price)}`,
              pct(c.expected_return_pct),
              c.ai_score ?? '—',
              c.source,
              c.stop_loss === null ? '—' : `₹${num(c.stop_loss)}`,
              c.target1 === null ? '—' : `₹${num(c.target1)}`,
              <span key="w" className="text-zinc-500">{c.reason}</span>,
            ])}
            empty="No BUY or SELL calls saved yet. Calls are saved each time research or the scanner lists one."
            sideCol={2} tradedCol={1} tradedSymbols={tradedSymbols} />
          <p className="text-xs text-zinc-500">Every call keeps the time, the LTP at that moment, the expected price and the AI score. Calls are never edited. Yellow rows are stocks the paper agent has actually traded.</p>
        </section>

        {selected && <StockPanel token={token} symbol={selected} pred={preds.get(selected)} live={ltp[selected]} onClose={() => setSelected(null)} />}

        <section className="space-y-3">
          <h2 className="text-sm font-semibold text-zinc-800 dark:text-zinc-200">Price forecasts: next session, week and month</h2>
          <ForecastTable
            rows={[...forecastRows.filter(p => tradedSymbols.has(p.symbol)), ...forecastRows.filter(p => !tradedSymbols.has(p.symbol))]}
            ltp={ltp} sort={sort} onSort={toggleSort} onPick={setSelected} traded={tradedSymbols} />
          <p className="text-xs text-zinc-500">
            LTP is the live last-traded price from NSE, refreshed every minute. AI score (0–100) is a ranking aid from the
            transparent score weights, not a probability of profit. Forecasts are model estimates with an interval.
            Click a column header to sort; click again to reverse.
          </p>
        </section>

        <section className="space-y-3">
          <h2 className="text-sm font-semibold text-zinc-800 dark:text-zinc-200">Target tracker: paper P&amp;L against 1–3% a day</h2>
          {tracker ? (
            <>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                <Card label="Days traded" value={String(tracker.days_traded)} />
                <Card label="Days in 1–3% band" value={`${tracker.days_in_band}`} />
                <Card label="Average daily return" value={tracker.average_daily_return_pct === null ? '—' : `${tracker.average_daily_return_pct.toFixed(2)}%`} />
                <Card label="Target" value="1% – 3% a day" sub="measured, not guaranteed" />
              </div>
              <Table head={['Date', 'Net P&L', 'Return on capital']}
                rows={[...tracker.series].reverse().map(s => [s.date, `₹${num(s.net_pnl, 0)}`, <span key="r" className={tone(s.return_pct)}>{pct(s.return_pct)}</span>])}
                empty="No closed paper trades yet. The tracker fills in as the agent trades." />
              <p className="text-xs text-zinc-500">{tracker.note}</p>
            </>
          ) : <p className="text-sm text-zinc-500">Loading tracker…</p>}
        </section>
      </main>
    </div>
  )
}
