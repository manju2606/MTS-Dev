'use client'

import { useCallback, useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { NavBar } from '@/components/nav-bar'
import {
  getNseMcpDashboard,
  getNseMcpStock,
  type NseDashboard,
  type NseMover,
  type NseStockDetail,
  type NseTradeIdea,
} from '@/lib/api'

// ── formatting helpers ────────────────────────────────────────────────────────

function num(v: number | null | undefined, digits = 2): string {
  return v === null || v === undefined || Number.isNaN(v)
    ? '—'
    : v.toLocaleString('en-IN', { maximumFractionDigits: digits, minimumFractionDigits: digits })
}

function pctText(v: number | null | undefined): string {
  return v === null || v === undefined ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(2)}%`
}

function pctClass(v: number | null | undefined): string {
  if (v === null || v === undefined || v === 0) return 'text-zinc-500'
  return v > 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-500 dark:text-red-400'
}

function compactINR(v: number | null | undefined): string {
  if (v === null || v === undefined) return '—'
  if (v >= 1e7) return `₹${(v / 1e7).toFixed(1)} Cr`
  if (v >= 1e5) return `₹${(v / 1e5).toFixed(1)} L`
  return `₹${num(v, 0)}`
}

function SignalPill({ signal }: { signal: string }) {
  const cls =
    signal === 'BUY'
      ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
      : signal === 'SELL'
        ? 'bg-red-100 text-red-700 dark:bg-red-950/60 dark:text-red-300'
        : 'bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300'
  return <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${cls}`}>{signal}</span>
}

function StatCard({ label, value, sub, subClass }: { label: string; value: string; sub?: string; subClass?: string }) {
  return (
    <div className="rounded-xl border border-zinc-200 bg-white p-3 dark:border-zinc-800 dark:bg-zinc-900">
      <p className="text-[10px] font-semibold uppercase tracking-wide text-zinc-400">{label}</p>
      <p className="mt-1 font-mono text-base font-semibold text-zinc-900 dark:text-zinc-50">{value}</p>
      {sub && <p className={`mt-0.5 font-mono text-xs ${subClass ?? 'text-zinc-500'}`}>{sub}</p>}
    </div>
  )
}

// ── sections ──────────────────────────────────────────────────────────────────

function MarketStrip({ data }: { data: NseDashboard }) {
  const m = data.market
  const nifty = m.live_benchmark
  const bank = m.key_benchmarks.find(b => b.name === 'Nifty Bank')
  const vix = m.india_vix
  const sb = m.stock_breadth
  const val = m.valuation_nifty50
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
      <StatCard
        label="Nifty 50"
        value={num(nifty?.last)}
        sub={nifty ? `${pctText(nifty.percChange)} (${num(nifty.change)})` : '—'}
        subClass={pctClass(nifty?.percChange)}
      />
      <StatCard
        label="Nifty Bank"
        value={num(bank?.last)}
        sub={bank ? pctText(bank.percChange) : '—'}
        subClass={pctClass(bank?.percChange)}
      />
      <StatCard
        label="India VIX"
        value={num(vix.level)}
        sub={`${pctText(vix.change_1d_pct)} today · ${vix.direction_1w ?? '—'} 1W`}
        subClass={pctClass(vix.change_1d_pct)}
      />
      <StatCard
        label="Stock breadth"
        value={sb ? `${sb.up_pct.toFixed(1)}% up` : '—'}
        sub={sb ? `${sb.up} up · ${sb.down} down · ${sb.reading}` : undefined}
      />
      <StatCard
        label="Nifty 50 P/E"
        value={num(val.pe, 1)}
        sub={val.pe_percentile_2y !== null ? `${val.pe_percentile_2y.toFixed(0)}th percentile (2Y)` : undefined}
      />
    </div>
  )
}

function IdeasTable({
  ideas,
  selected,
  onSelect,
}: {
  ideas: NseTradeIdea[]
  selected: string | null
  onSelect: (i: NseTradeIdea) => void
}) {
  if (ideas.length === 0) {
    return (
      <p className="rounded-xl border border-dashed border-zinc-300 p-6 text-center text-sm text-zinc-500 dark:border-zinc-700">
        No stock met enough rules for this horizon right now.
      </p>
    )
  }
  const th = 'px-3 py-2 text-left text-[10px] font-semibold uppercase tracking-wide text-zinc-400'
  const td = 'px-3 py-2 text-xs'
  return (
    <div className="overflow-x-auto rounded-xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900">
      <table className="w-full">
        <thead>
          <tr className="border-b border-zinc-100 dark:border-zinc-800">
            {['Symbol', 'Signal', 'Entry', 'Stop', 'Target', 'R:R', 'Conf.', 'Holding', 'Why'].map(h => (
              <th key={h} className={th}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {ideas.map(i => (
            <tr
              key={`${i.symbol}-${i.signal}`}
              onClick={() => onSelect(i)}
              className={`cursor-pointer border-b border-zinc-50 hover:bg-zinc-50 dark:border-zinc-800/50 dark:hover:bg-zinc-800/40 ${
                selected === i.symbol ? 'bg-indigo-50/60 dark:bg-indigo-950/30' : ''
              }`}
            >
              <td className={`${td} font-semibold text-zinc-900 dark:text-zinc-50`}>{i.symbol}</td>
              <td className={td}><SignalPill signal={i.signal} /></td>
              <td className={`${td} font-mono`}>₹{num(i.entry_price)}</td>
              <td className={`${td} font-mono text-red-500 dark:text-red-400`}>₹{num(i.stop_loss)}</td>
              <td className={`${td} font-mono text-emerald-600 dark:text-emerald-400`}>₹{num(i.target)}</td>
              <td className={`${td} font-mono`}>{num(i.risk_reward_ratio, 1)}</td>
              <td className={`${td} font-mono`}>{Math.round(i.confidence * 100)}%</td>
              <td className={`${td} text-zinc-500`}>{i.holding_period}</td>
              <td className={`${td} max-w-xs text-zinc-500`}>
                <span className="line-clamp-2" title={i.rules.map(r => `${r.passed ? '✓' : '✗'} ${r.label}`).join('\n')}>
                  {i.explanation}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function SizingPanel({ idea }: { idea: NseTradeIdea | null }) {
  const [capital, setCapital] = useState(100000)
  const [riskPct, setRiskPct] = useState(1)
  if (!idea || idea.entry_price === null || idea.stop_loss === null) {
    return (
      <p className="text-xs text-zinc-500">Click a row above to size that trade against your capital and risk limit.</p>
    )
  }
  const riskPerShare = Math.abs(idea.entry_price - idea.stop_loss)
  const maxRisk = capital * (riskPct / 100)
  const qty = riskPerShare > 0 ? Math.floor(maxRisk / riskPerShare) : 0
  return (
    <div className="grid gap-3 md:grid-cols-[1fr_1fr_2fr]">
      <label className="text-xs text-zinc-500">
        Capital (₹)
        <input
          type="number"
          min={0}
          value={capital}
          onChange={e => setCapital(Number(e.target.value) || 0)}
          className="mt-1 w-full rounded-lg border border-zinc-200 bg-white px-3 py-1.5 font-mono text-sm dark:border-zinc-700 dark:bg-zinc-800"
        />
      </label>
      <label className="text-xs text-zinc-500">
        Risk per trade (%)
        <input
          type="number"
          min={0}
          step={0.25}
          value={riskPct}
          onChange={e => setRiskPct(Number(e.target.value) || 0)}
          className="mt-1 w-full rounded-lg border border-zinc-200 bg-white px-3 py-1.5 font-mono text-sm dark:border-zinc-700 dark:bg-zinc-800"
        />
      </label>
      <div className="rounded-lg bg-zinc-50 p-3 text-xs dark:bg-zinc-800/60">
        <p className="font-semibold text-zinc-800 dark:text-zinc-100">
          {idea.symbol} · {idea.signal} · max position {qty} shares
        </p>
        <p className="mt-1 text-zinc-500">
          Risk ₹{num(maxRisk, 0)} ÷ ₹{num(riskPerShare)} per share (entry ₹{num(idea.entry_price)} to stop ₹
          {num(idea.stop_loss)}) · position value ≈ {compactINR(qty * idea.entry_price)}
        </p>
      </div>
    </div>
  )
}

function Movers({ title, rows }: { title: string; rows: NseMover[] }) {
  return (
    <div className="rounded-xl border border-zinc-200 bg-white p-3 dark:border-zinc-800 dark:bg-zinc-900">
      <p className="mb-2 text-xs font-semibold text-zinc-700 dark:text-zinc-200">{title}</p>
      <ul className="divide-y divide-zinc-100 dark:divide-zinc-800">
        {rows.slice(0, 8).map(r => (
          <li key={r.symbol} className="flex items-center justify-between py-1.5 text-xs">
            <span className="font-semibold text-zinc-800 dark:text-zinc-100">{r.symbol}</span>
            <span className="font-mono text-zinc-600 dark:text-zinc-300">₹{num(r.ltp)}</span>
            <span className={`w-16 text-right font-mono ${pctClass(r.pct_change)}`}>{pctText(r.pct_change)}</span>
          </li>
        ))}
        {rows.length === 0 && <li className="py-2 text-xs text-zinc-400">No data</li>}
      </ul>
    </div>
  )
}

function StockLookup({ token }: { token: string }) {
  const [query, setQuery] = useState('')
  const [detail, setDetail] = useState<NseStockDetail | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function lookup() {
    const sym = query.trim().toUpperCase()
    if (!sym) return
    setBusy(true); setErr(null)
    try {
      setDetail(await getNseMcpStock(token, sym))
    } catch (e) {
      setDetail(null)
      setErr(e instanceof Error ? e.message : 'Lookup failed')
    } finally {
      setBusy(false)
    }
  }

  const s = detail?.snapshot
  return (
    <section className="rounded-xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="text-sm font-semibold text-zinc-900 dark:text-zinc-50">Stock lookup</h2>
        <input
          value={query}
          onChange={e => setQuery(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && lookup()}
          placeholder="NSE symbol, e.g. RELIANCE"
          className="ml-auto w-52 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-sm dark:border-zinc-700 dark:bg-zinc-800"
        />
        <button
          onClick={lookup}
          disabled={busy}
          className="rounded-lg bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50"
        >
          {busy ? 'Loading…' : 'Check'}
        </button>
      </div>
      {err && <p className="text-xs text-red-500">{err}</p>}
      {s && detail && (
        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-2 text-xs md:grid-cols-4 lg:grid-cols-6">
            {[
              ['LTP', `₹${num(s.ltp)}`],
              ['Day change', pctText(s.pct_change)],
              ['Day range', `${num(s.low)} – ${num(s.high)}`],
              ['20 / 50 / 200 DMA', `${num(s.ma20, 0)} / ${num(s.ma50, 0)} / ${num(s.ma200, 0)}`],
              ['52W range pos.', s.pos52 === null ? '—' : `${s.pos52.toFixed(0)}%`],
              ['1M / 1Y return', `${pctText(s.perf_1m)} / ${pctText(s.perf_1y)}`],
            ].map(([k, v]) => (
              <div key={k} className="rounded-lg bg-zinc-50 p-2 dark:bg-zinc-800/60">
                <p className="text-[10px] uppercase tracking-wide text-zinc-400">{k}</p>
                <p className="font-mono text-zinc-800 dark:text-zinc-100">{v}</p>
              </div>
            ))}
          </div>
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-zinc-100 text-left text-[10px] uppercase tracking-wide text-zinc-400 dark:border-zinc-800">
                <th className="py-1.5">Horizon</th><th>Signal</th><th>Entry</th><th>Stop</th><th>Target</th><th>Conf.</th><th>Rules met</th>
              </tr>
            </thead>
            <tbody>
              {detail.evaluations.map(e => (
                <tr key={e.horizon} className="border-b border-zinc-50 dark:border-zinc-800/50">
                  <td className="py-1.5 font-medium text-zinc-700 dark:text-zinc-200">{e.horizon.replace('_', ' ')}</td>
                  <td><SignalPill signal={e.signal} /></td>
                  <td className="font-mono">₹{num(e.entry_price)}</td>
                  <td className="font-mono">₹{num(e.stop_loss)}</td>
                  <td className="font-mono">₹{num(e.target)}</td>
                  <td className="font-mono">{Math.round(e.confidence * 100)}%</td>
                  <td className="text-zinc-500">{e.rules.filter(r => r.passed).length}/{e.rules.length}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {detail.warnings.length > 0 && (
            <p className="text-[11px] text-amber-600 dark:text-amber-400">Some data was unavailable: {detail.warnings.join('; ')}</p>
          )}
        </div>
      )}
    </section>
  )
}

// ── page ──────────────────────────────────────────────────────────────────────

const HORIZON_FALLBACK = 'intraday_long'

export default function NseMcpView() {
  const router = useRouter()
  const [token, setToken] = useState('')
  const [authChecked, setAuthChecked] = useState(false)
  const [data, setData] = useState<NseDashboard | null>(null)
  const [stale, setStale] = useState(false)
  const [building, setBuilding] = useState(false)
  const [loading, setLoading] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [activeKey, setActiveKey] = useState(HORIZON_FALLBACK)
  const [selected, setSelected] = useState<NseTradeIdea | null>(null)

  const load = useCallback(async (t: string) => {
    setLoading(true); setErr(null)
    try {
      const res = await getNseMcpDashboard(t)
      if (res.status === 'ready') {
        setData(res.data)
        setStale(res.stale)
        setBuilding(false)
      } else {
        // Backend is building the dashboard in the background; poll until it's ready.
        setBuilding(true)
      }
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Failed to load NSE data')
      setBuilding(false)
    } finally {
      setLoading(false)
    }
  }, [])

  // While the backend builds the dashboard, re-check every 3 seconds.
  useEffect(() => {
    if (!building || !token) return
    const id = setTimeout(() => load(token), 3000)
    return () => clearTimeout(id)
  }, [building, token, load])

  useEffect(() => {
    const t = localStorage.getItem('mts_token')
    if (!t) { router.replace('/login'); return }
    setToken(t)
    setAuthChecked(true)
    load(t)
  }, [router, load])

  if (!authChecked) return null

  const meta = data?.horizon_meta ?? []
  const current = meta.find(h => h.key === activeKey) ?? meta[0]
  const ideas = data && current ? data.horizons[current.key] ?? [] : []

  return (
    <div className="min-h-full bg-zinc-50 dark:bg-zinc-950">
      <NavBar active="NSE MCP" />
      <main className="mx-auto max-w-7xl space-y-6 px-4 py-8">
        <div className="flex flex-wrap items-end gap-3">
          <div>
            <h1 className="text-lg font-semibold text-zinc-900 dark:text-zinc-50">NSE MCP Dashboard</h1>
            <p className="text-xs text-zinc-400">
              Live & end-of-day NSE data from NSE&apos;s MCP servers · rule-based trade screens
              {data && ` · trade date ${data.trade_date} · updated ${data.generated_at.replace('T', ' ')}`}
            </p>
          </div>
          <button
            onClick={() => load(token)}
            disabled={loading}
            className="ml-auto rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-sm text-zinc-700 hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-200"
          >
            {loading ? 'Refreshing…' : 'Refresh'}
          </button>
        </div>

        <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300">
          Educational and research output only. These are mechanical screens on NSE data, not investment advice or a
          recommendation to buy or sell. Results are cached for 10 minutes. Intraday screens use the latest quote and
          show only during or just after the session; BTST, swing, short and long-term use the last close.
        </p>

        {err && <p className="text-sm text-red-500">{err}</p>}
        {!data && building && (
          <p className="text-sm text-zinc-500">
            Building the NSE dashboard in the background. This page refreshes itself; the first build usually takes under a minute.
          </p>
        )}
        {stale && data && (
          <p className="text-xs text-amber-600 dark:text-amber-400">Showing cached data. Click Refresh for the latest.</p>
        )}

        {data && (
          <>
            <MarketStrip data={data} />

            <section className="space-y-3">
              <div className="flex flex-wrap gap-2">
                {meta.map(h => (
                  <button
                    key={h.key}
                    onClick={() => { setActiveKey(h.key); setSelected(null) }}
                    className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
                      h.key === current?.key
                        ? 'bg-indigo-600 text-white'
                        : 'border border-zinc-200 bg-white text-zinc-700 hover:bg-zinc-100 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-200'
                    }`}
                  >
                    {h.label} <span className="opacity-70">({data.horizons[h.key]?.length ?? 0})</span>
                  </button>
                ))}
              </div>
              {current && (
                <p className="text-xs text-zinc-500">
                  {current.label} · {current.side === 'BUY' ? 'long' : 'short'} · holding: {current.holding_period}. Click a row to size it below.
                </p>
              )}
              <IdeasTable
                ideas={ideas}
                selected={selected?.symbol ?? null}
                onSelect={setSelected}
              />
              <div className="rounded-xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
                <h2 className="mb-2 text-sm font-semibold text-zinc-900 dark:text-zinc-50">Position sizing</h2>
                <SizingPanel idea={selected} />
              </div>
            </section>

            <section className="grid gap-3 md:grid-cols-3">
              <Movers title="Top gainers (last close)" rows={data.movers.gainers} />
              <Movers title="Top losers (last close)" rows={data.movers.losers} />
              <Movers title="Most active by value" rows={data.movers.most_active_value} />
            </section>

            <StockLookup token={token} />

            {data.warnings.length > 0 && (
              <details className="text-xs text-zinc-500">
                <summary className="cursor-pointer">{data.warnings.length} data request(s) unavailable</summary>
                <ul className="mt-2 list-disc pl-5">
                  {data.warnings.map((w, i) => <li key={i}>{w}</li>)}
                </ul>
              </details>
            )}
          </>
        )}
      </main>
    </div>
  )
}
