'use client'

import { useCallback, useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { NavBar } from '@/components/nav-bar'
import {
  getMe,
  getInsightsAllocation,
  getInsightsMissed,
  getInsightsOptimizer,
  getInsightsQuality,
  getRegimeCurrent,
  getRegimeHistory,
  getMultiTimeframe,
  getEarlyOpportunity,
  type EarlyOpportunity,
  getModelLeaderboard,
  getModelDrift,
  getWinRate,
  type WinRateReport,
  type WinRateStats,
  promoteModel,
  type ModelRow,
  type DriftReport,
  type MtfAnalysis,
  type Regime,
  setInsightsSetting,
  type Allocation,
  type DecisionQuality,
  type MissedOpportunities,
  type Optimizer,
} from '@/lib/api'

type Tab = 'regime' | 'mtf' | 'early' | 'models' | 'winrate' | 'missed' | 'quality' | 'allocation' | 'optimizer'
const TABS: { id: Tab; label: string }[] = [
  { id: 'regime', label: 'Market regime' },
  { id: 'mtf', label: 'Multi-timeframe' },
  { id: 'early', label: 'Early radar' },
  { id: 'models', label: 'Model lab' },
  { id: 'winrate', label: 'Win rate' },
  { id: 'missed', label: 'Missed opportunities' },
  { id: 'quality', label: 'Decision quality' },
  { id: 'allocation', label: 'Capital allocation' },
  { id: 'optimizer', label: 'Optimizer' },
]

const num = (v: number | null | undefined, d = 2) =>
  v === null || v === undefined || Number.isNaN(v)
    ? '—'
    : v.toLocaleString('en-IN', { maximumFractionDigits: d, minimumFractionDigits: d })
const pct = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${(v * 100).toFixed(0)}%`)
const stamp = (d: Date) => d.toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour12: false })

function Panel({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
      <h2 className="text-sm font-semibold">{title}</h2>
      {note && <p className="mt-1 text-xs text-gray-500">{note}</p>}
      <div className="mt-3">{children}</div>
    </section>
  )
}

const TREND_LABEL: Record<string, string> = {
  strong_bullish: 'Strong bullish', weak_bullish: 'Weak bullish', strong_bearish: 'Strong bearish',
  weak_bearish: 'Weak bearish', sideways: 'Sideways', uncertain: 'Uncertain',
}
const VOL_LABEL: Record<string, string> = {
  high_volatility: 'High volatility', low_volatility: 'Low volatility',
  volatility_expansion: 'Volatility expansion', volatility_contraction: 'Volatility contraction',
  normal_volatility: 'Normal volatility',
}

export function RegimeTab({ token }: { token: string }) {
  const [now, setNow] = useState<Regime | null>(null)
  const [hist, setHist] = useState<Regime[]>([])
  const [note, setNote] = useState('')
  const [err, setErr] = useState('')
  useEffect(() => {
    getRegimeCurrent(token).then(r => {
      if ('trend' in r) setNow(r); else setNote(r.detail)
    }).catch(e => setErr(e instanceof Error ? e.message : 'Failed to load'))
    getRegimeHistory(token, 60).then(setHist).catch(() => setHist([]))
  }, [token])
  return (
    <Panel
      title="Market regime"
      note="Classified from observed daily bars of Nifty, Bank Nifty and India VIX. These describe the market now; they are not forecasts. Suggested strategy types are hints only, and no risk limit changes automatically."
    >
      {err && <p className="text-sm text-red-600">{err}</p>}
      {!now && !err && <p className="text-sm text-gray-500">{note || 'Loading…'}</p>}
      {now && (
        <div className="space-y-3 text-xs">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <div className="rounded border p-3"><div className="text-gray-500">Trend</div><div className="text-base font-semibold">{TREND_LABEL[now.trend] ?? now.trend}</div></div>
            <div className="rounded border p-3"><div className="text-gray-500">Volatility</div><div className="text-base font-semibold">{VOL_LABEL[now.volatility] ?? now.volatility}</div></div>
            <div className="rounded border p-3"><div className="text-gray-500">Confidence</div><div className="text-base font-semibold capitalize">{now.confidence}</div></div>
          </div>
          <p className="text-gray-600">{now.volatility_note}</p>
          <p>Suggested strategy types: {now.strategy_hints.length ? now.strategy_hints.join(', ') : 'none (no clear regime)'}</p>
          <details className="text-gray-500">
            <summary className="cursor-pointer">Evidence (as of {now.as_of}, computed {now.computed_at} IST)</summary>
            <pre className="mt-2 overflow-x-auto">{JSON.stringify(now.evidence, null, 2)}</pre>
          </details>
          <p className="text-gray-400">{now.source}</p>
          {hist.length > 0 && (
            <div>
              <div className="mb-1 mt-2 font-medium">Last {hist.length} sessions</div>
              <div className="flex flex-wrap gap-1">
                {[...hist].reverse().map(h => (
                  <span key={h.as_of} title={`${h.as_of}: ${TREND_LABEL[h.trend] ?? h.trend}, ${VOL_LABEL[h.volatility] ?? h.volatility}`}
                    className={`rounded px-1.5 py-0.5 text-[10px] ${h.trend.includes('bullish') ? 'bg-green-100 text-green-800' : h.trend.includes('bearish') ? 'bg-red-100 text-red-800' : h.trend === 'uncertain' ? 'bg-amber-100 text-amber-800' : 'bg-gray-100 text-gray-700'}`}>
                    {h.as_of.slice(5)}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </Panel>
  )
}

const TF_ORDER = ['1W', '1D', '1H', '15m', '5m']

export function MtfTab({ token }: { token: string }) {
  const [symbol, setSymbol] = useState('RELIANCE')
  const [data, setData] = useState<MtfAnalysis | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const run = useCallback(() => {
    if (!symbol.trim()) return
    setBusy(true); setErr('')
    getMultiTimeframe(token, symbol.trim())
      .then(setData)
      .catch(e => { setErr(e instanceof Error ? e.message : 'Failed to analyse'); setData(null) })
      .finally(() => setBusy(false))
  }, [token, symbol])
  useEffect(() => { run() }, [run])
  return (
    <Panel
      title="Multi-timeframe alignment"
      note="Weekly 20%, daily 25%, hourly 20%, 15-minute 20%, 5-minute 15%. Uses closed candles only. Observed data, not a forecast."
    >
      <form className="mb-3 flex items-center gap-2 text-xs" onSubmit={e => { e.preventDefault(); run() }}>
        <input value={symbol} onChange={e => setSymbol(e.target.value.toUpperCase())}
          className="w-40 rounded border px-2 py-1" placeholder="NSE symbol" />
        <button type="submit" disabled={busy} className="rounded bg-blue-600 px-3 py-1 text-white disabled:opacity-50">
          {busy ? 'Analysing…' : 'Analyse'}
        </button>
      </form>
      {err && <p className="text-sm text-red-600">{err}</p>}
      {data && (
        <div className="space-y-3 text-xs">
          <div className="flex flex-wrap items-baseline gap-4">
            <div className="text-base font-semibold capitalize">{data.label.replace('_', ' ')}</div>
            <div>Alignment score {data.alignment_score === null ? '—' : data.alignment_score.toFixed(2)}</div>
            <div className="text-gray-500">Weight used {(data.weight_used * 100).toFixed(0)}%</div>
            {data.incomplete && <div className="text-amber-700">Excluded: {data.excluded_timeframes.join(', ')} (not enough closed candles)</div>}
          </div>
          <table className="w-full text-left">
            <thead className="text-gray-500"><tr>
              <th className="p-1">Timeframe</th><th className="p-1">Weight</th><th className="p-1">Trend</th><th className="p-1">Score</th>
              <th className="p-1">RSI</th><th className="p-1">ADX</th><th className="p-1">MACD hist</th><th className="p-1">ATR %</th>
              <th className="p-1">Breakout</th><th className="p-1">Rel. volume</th>
            </tr></thead>
            <tbody>
              {TF_ORDER.map(tf => {
                const f = data.timeframes[tf]
                if (!f) return null
                return (
                  <tr key={tf} className="border-t border-gray-100 dark:border-gray-800">
                    <td className="p-1 font-medium">{tf}</td>
                    <td className="p-1">{((data.weights[tf] ?? 0) * 100).toFixed(0)}%</td>
                    <td className="p-1">{f.status !== 'ok' ? `not enough data (${f.bars ?? 0} bars)` : f.trend}</td>
                    <td className="p-1">{f.score ?? '—'}</td>
                    <td className="p-1">{num(f.rsi14, 1)}</td>
                    <td className="p-1">{num(f.adx14, 1)}</td>
                    <td className="p-1">{num(f.macd_hist, 3)}</td>
                    <td className="p-1">{num(f.atr14_pct, 2)}</td>
                    <td className="p-1">{f.breakout?.replace(/_/g, ' ') ?? '—'}</td>
                    <td className="p-1">{num(f.relative_volume, 2)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          <p className="text-gray-400">{data.source} · as of {data.as_of} IST</p>
        </div>
      )}
    </Panel>
  )
}

const SIGNAL_LABEL: Record<string, string> = {
  compression: 'Volatility compression', volume_expansion: 'Volume expansion', acceleration: 'Momentum acceleration',
  relative_strength: 'Relative strength vs Nifty', breakout_prep: 'Breakout preparation',
}

export function EarlyTab({ token }: { token: string }) {
  const [symbol, setSymbol] = useState('RELIANCE')
  const [data, setData] = useState<EarlyOpportunity | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const run = useCallback(() => {
    if (!symbol.trim()) return
    setBusy(true); setErr('')
    getEarlyOpportunity(token, symbol.trim())
      .then(setData)
      .catch(e => { setErr(e instanceof Error ? e.message : 'Failed to analyse'); setData(null) })
      .finally(() => setBusy(false))
  }, [token, symbol])
  useEffect(() => { run() }, [run])
  return (
    <Panel
      title="Early opportunity radar"
      note="Setups that may be forming on daily bars. A watch item only: it does not authorize a trade. A trade needs the confirmation condition on a closed candle and the normal risk checks."
    >
      <form className="mb-3 flex items-center gap-2 text-xs" onSubmit={e => { e.preventDefault(); run() }}>
        <input value={symbol} onChange={e => setSymbol(e.target.value.toUpperCase())}
          className="w-40 rounded border px-2 py-1" placeholder="NSE symbol" />
        <button type="submit" disabled={busy} className="rounded bg-blue-600 px-3 py-1 text-white disabled:opacity-50">
          {busy ? 'Scanning…' : 'Scan'}
        </button>
      </form>
      {err && <p className="text-sm text-red-600">{err}</p>}
      {data && data.status !== 'ok' && <p className="text-sm text-gray-500">Not enough daily history to score this stock.</p>}
      {data && data.status === 'ok' && (
        <div className="space-y-3 text-xs">
          <div className="flex flex-wrap items-baseline gap-4">
            <div className="text-base font-semibold capitalize">{data.direction} setup</div>
            <div>Early score <b>{data.score}</b> / 100</div>
            <div className="rounded bg-amber-100 px-2 py-0.5 text-amber-800">Watch only · not a trade signal</div>
          </div>
          <ul className="space-y-1">
            {Object.entries(SIGNAL_LABEL).map(([k, label]) => (
              <li key={k}><span className={data.signals?.[k] ? 'text-green-700' : 'text-gray-400'}>{data.signals?.[k] ? '✔' : '✖'}</span> {label}</li>
            ))}
          </ul>
          <div className="text-gray-600">
            <div>Entry confirmation: {data.entry_confirmation}</div>
            <div>Invalidation: {data.invalidation}</div>
          </div>
          {data.evidence && (
            <div className="text-gray-500">
              ATR vs 60-day median {num(data.evidence.atr_vs_60d_median, 2)} · 3-day volume vs 20-day {num(data.evidence.volume_ratio_3d_vs_20d, 2)}x ·
              5d {num(data.evidence.return_5d_pct, 2)}% · 10d {num(data.evidence.return_10d_pct, 2)}% · 20d {num(data.evidence.return_20d_pct, 2)}%
            </div>
          )}
          <p className="text-gray-400">{data.source} · as of {data.as_of} IST</p>
        </div>
      )}
    </Panel>
  )
}

function StatsRow({ label, s }: { label: string; s: WinRateStats }) {
  const money = (v: number | null) => (v === null ? '—' : `${v >= 0 ? '+' : ''}₹${num(v, 0)}`)
  return (
    <tr className="border-t border-gray-100 dark:border-gray-800">
      <td className="p-1 font-medium">{label}{!s.reliable && <span className="ml-1 text-[10px] text-amber-700">(few trades)</span>}</td>
      <td className="p-1">{s.trades}</td>
      <td className="p-1">{s.win_rate_pct === null ? '—' : `${s.win_rate_pct.toFixed(1)}%`}</td>
      <td className="p-1">{money(s.avg_win)}</td>
      <td className="p-1">{money(s.avg_loss)}</td>
      <td className="p-1">{money(s.expectancy)}</td>
      <td className="p-1">{s.profit_factor === null ? '—' : s.profit_factor.toFixed(2)}</td>
      <td className={`p-1 ${s.net_pnl >= 0 ? 'text-green-700' : 'text-red-700'}`}>{money(s.net_pnl)}</td>
    </tr>
  )
}

export function WinRateTab({ token }: { token: string }) {
  const [data, setData] = useState<WinRateReport | null>(null)
  const [err, setErr] = useState('')
  const [loadedAt, setLoadedAt] = useState('')
  useEffect(() => {
    getWinRate(token)
      .then(r => { setData(r); setLoadedAt(stamp(new Date())) })
      .catch(e => setErr(e instanceof Error ? e.message : 'Failed to load'))
  }, [token])
  const head = (
    <tr className="text-gray-500">
      <th className="p-1">Group</th><th className="p-1">Trades</th><th className="p-1">Win rate</th>
      <th className="p-1">Avg win</th><th className="p-1">Avg loss</th><th className="p-1">Expectancy</th>
      <th className="p-1">Profit factor</th><th className="p-1">Net P&amp;L</th>
    </tr>
  )
  const block = (title: string, rows: Record<string, WinRateStats>) => (
    <div className="mt-4">
      <div className="mb-1 text-xs font-medium">{title}</div>
      {Object.keys(rows).length === 0 ? (
        <p className="text-xs text-gray-500">No closed trades yet.</p>
      ) : (
        <table className="w-full text-left text-xs"><thead>{head}</thead><tbody>
          {Object.entries(rows).map(([k, v]) => <StatsRow key={k} label={k} s={v} />)}
        </tbody></table>
      )}
    </div>
  )
  return (
    <Panel
      title="Win rate"
      note="Closed paper trades only. Groups under 30 trades are not yet reliable. Paper results are not a forecast."
    >
      {err && <p className="text-sm text-red-600">{err}</p>}
      {!data && !err && <p className="text-sm text-gray-500">Loading…</p>}
      {data && (
        <>
          <div className="mb-2 text-xs text-gray-500">Updated {loadedAt} IST</div>
          <table className="w-full text-left text-xs"><thead>{head}</thead><tbody>
            <StatsRow label="All trades" s={data.overall} />
          </tbody></table>
          {block("By strategy", data.by_strategy)}
          {block("By exit reason", data.by_exit_reason)}
          {block("By time of day", data.by_time_of_day)}
        </>
      )}
    </Panel>
  )
}

export function ModelsTab({ token, isAdmin }: { token: string; isAdmin: boolean }) {
  const [horizon, setHorizon] = useState<'daily' | 'weekly' | 'monthly'>('daily')
  const [rows, setRows] = useState<ModelRow[]>([])
  const [drift, setDrift] = useState<DriftReport | null>(null)
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const load = useCallback(() => {
    setErr('')
    getModelLeaderboard(token, horizon).then(setRows).catch(e => setErr(e instanceof Error ? e.message : 'Failed to load'))
    getModelDrift(token, horizon).then(setDrift).catch(() => setDrift(null))
  }, [token, horizon])
  useEffect(() => { load() }, [load])

  async function promote(r: ModelRow) {
    const note = window.prompt(`Why promote ${r.version} to champion? (min 3 characters)`, '')
    if (!note || note.trim().length < 3) return
    setBusy(true); setErr(''); setMsg('')
    try {
      const out = await promoteModel(token, r.version_id, note.trim())
      setMsg(`${out.version} is now the champion${out.replaced ? `; ${out.replaced} retired` : ''}.`)
      load()
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Promotion refused')
    } finally {
      setBusy(false)
    }
  }

  const pct1 = (v?: number) => (v === undefined || v === null ? '—' : `${(v * 100).toFixed(1)}%`)
  const n3 = (v?: number) => (v === undefined || v === null ? '—' : v.toFixed(3))
  return (
    <Panel
      title="Model lab"
      note="Every training run is a challenger. Only an admin can promote one, and only if it passes the gates against the champion on the same test folds. Nothing is promoted automatically. Forecasts use the champion only. Test metrics are research results, not paper trades."
    >
      <div className="mb-3 flex items-center gap-3 text-xs">
        <label>Horizon
          <select className="ml-2 rounded border px-2 py-1" value={horizon} onChange={e => setHorizon(e.target.value as typeof horizon)}>
            <option value="daily">Next session</option>
            <option value="weekly">5 sessions</option>
            <option value="monthly">20 sessions</option>
          </select>
        </label>
      </div>
      {err && <p className="mb-2 text-sm text-red-600">{err}</p>}
      {msg && <p className="mb-2 text-sm text-green-700">{msg}</p>}
      {drift && (
        <div className="mb-3 rounded border p-3 text-xs">
          <div className="font-medium">Drift: <span className={drift.overall === 'OK' ? 'text-green-700' : drift.overall === 'WATCH' ? 'text-amber-700' : 'text-red-700'}>{drift.overall}</span> · champion {drift.version}</div>
          <ul className="mt-1 space-y-0.5">
            {drift.checks.map(c => <li key={c.kind + c.metric}>{c.kind}: {c.metric} = {c.value} · {c.status}</li>)}
          </ul>
          {drift.checks.length === 0 && <div className="text-gray-500">Not enough recent data to check drift.</div>}
          <div className="mt-1 text-gray-400">{drift.note}</div>
        </div>
      )}
      {rows.length === 0 && !err && <p className="text-sm text-gray-500">No models trained for this horizon yet.</p>}
      {rows.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-gray-500"><tr>
              <th className="p-1">Model</th><th className="p-1">Status</th><th className="p-1">Test rows</th><th className="p-1">Direction</th>
              <th className="p-1">Brier (up)</th><th className="p-1">Log loss</th><th className="p-1">F1 (up)</th><th className="p-1">Calibration error</th>
              <th className="p-1">Signal expectancy</th><th className="p-1">Top features</th><th className="p-1"></th>
            </tr></thead>
            <tbody>
              {rows.map(r => {
                const m = r.metrics
                const gates = m.vs_champion?.promotion_gates
                const canPromote = isAdmin && r.status === 'challenger' && !busy
                return (
                  <tr key={r.version_id} className={`border-t border-gray-100 align-top dark:border-gray-800 ${r.status === 'champion' ? 'bg-blue-50 dark:bg-blue-950' : ''}`}>
                    <td className="p-1"><div className="font-medium">{r.algorithm}</div><div className="text-gray-400">{r.version}</div></td>
                    <td className="p-1 capitalize">{r.status}{r.promoted_by && <div className="text-gray-400">by {r.promoted_by}</div>}</td>
                    <td className="p-1">{m.test_rows ?? '—'}</td>
                    <td className="p-1">{pct1(m.directional_accuracy)}{m.vs_champion?.directional_accuracy_delta !== undefined && m.vs_champion?.directional_accuracy_delta !== null && <div className="text-gray-400">vs champion {m.vs_champion.directional_accuracy_delta >= 0 ? '+' : ''}{(m.vs_champion.directional_accuracy_delta * 100).toFixed(1)} pts</div>}</td>
                    <td className="p-1">{n3(m.brier_up)}</td>
                    <td className="p-1">{n3(m.log_loss)}</td>
                    <td className="p-1">{n3(m.f1_up)}</td>
                    <td className="p-1">{n3(m.calibration_ece_up)}</td>
                    <td className="p-1">{m.signal?.expectancy_pct ?? '—'}%{m.signal?.profit_factor != null && <div className="text-gray-400">PF {m.signal.profit_factor}</div>}</td>
                    <td className="p-1">{r.top_features.slice(0, 3).map(f => f.feature).join(', ') || '—'}</td>
                    <td className="p-1">
                      {r.status === 'challenger' && gates && (
                        <ul className="mb-1 text-[10px] text-gray-500">
                          {Object.entries(gates).map(([k, ok]) => <li key={k}>{ok ? '✔' : '✖'} {k.replace(/_/g, ' ')}</li>)}
                        </ul>
                      )}
                      {r.status === 'challenger' && (
                        <button disabled={!canPromote} onClick={() => promote(r)}
                          className="rounded bg-blue-600 px-2 py-1 text-white disabled:opacity-40">Promote</button>
                      )}
                      {r.status === 'challenger' && !isAdmin && <div className="text-gray-400">admin only</div>}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}

export function MissedTab({ token }: { token: string }) {
  const [data, setData] = useState<MissedOpportunities | null>(null)
  const [err, setErr] = useState('')
  const [days, setDays] = useState(7)
  useEffect(() => {
    setErr('')
    getInsightsMissed(token, days).then(setData).catch(e => setErr(e instanceof Error ? e.message : 'Failed to load'))
  }, [token, days])
  return (
    <Panel
      title="Missed opportunities"
      note="Calls at or above the entry score that produced no order. Outcomes are hypothetical: they show what would have happened, not what the engine earned."
    >
      <div className="mb-3 flex items-center gap-3 text-xs">
        <label>Days
          <select className="ml-2 rounded border px-2 py-1" value={days} onChange={e => setDays(Number(e.target.value))}>
            {[1, 3, 7, 14, 30].map(d => <option key={d} value={d}>{d}</option>)}
          </select>
        </label>
        {data && (
          <span className="text-gray-500">
            {data.count} missed · min score {data.min_score} · {data.evaluated} evaluated · {data.would_have_hit_target} would have hit target
          </span>
        )}
      </div>
      {err && <p className="text-sm text-red-600">{err}</p>}
      {!data && !err && <p className="text-sm text-gray-500">Loading…</p>}
      {data && data.items.length === 0 && <p className="text-sm text-gray-500">No missed calls in this window.</p>}
      {data && data.items.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-gray-500"><tr>
              <th className="p-1">Time (IST)</th><th className="p-1">Symbol</th><th className="p-1">Call</th>
              <th className="p-1">Score</th><th className="p-1">Ref price</th><th className="p-1">Reason not traded</th>
              <th className="p-1">Hypothetical result</th>
            </tr></thead>
            <tbody>
              {data.items.map((i, idx) => (
                <tr key={`${i.symbol}-${i.predicted_at}-${idx}`} className="border-t border-gray-100 dark:border-gray-800">
                  <td className="p-1">{i.predicted_at.replace('T', ' ')}</td>
                  <td className="p-1 font-medium">{i.symbol}</td>
                  <td className={`p-1 ${i.decision === 'BUY' ? 'text-green-700' : 'text-red-700'}`}>{i.decision} · {i.horizon}</td>
                  <td className="p-1">{i.ai_score}</td>
                  <td className="p-1">{num(i.reference_price)}</td>
                  <td className="p-1">{i.reason}</td>
                  <td className="p-1">
                    {i.outcome
                      ? `${i.outcome.return_pct >= 0 ? '+' : ''}${num(i.outcome.return_pct)}% · ${i.outcome.target_hit ? 'target' : i.outcome.stop_hit ? 'stop' : 'neither'}`
                      : 'not yet evaluated'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}

export function QualityTab({ token }: { token: string }) {
  const [data, setData] = useState<DecisionQuality | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => {
    getInsightsQuality(token, 30).then(setData).catch(e => setErr(e instanceof Error ? e.message : 'Failed to load'))
  }, [token])
  return (
    <Panel title="Decision quality" note={`Evaluated calls, last 30 days. Groups with fewer than ${data?.min_sample ?? 20} calls are not flagged.`}>
      {err && <p className="text-sm text-red-600">{err}</p>}
      {!data && !err && <p className="text-sm text-gray-500">Loading…</p>}
      {data && data.alerts.length > 0 && (
        <ul className="mb-3 list-disc pl-5 text-xs text-amber-700">{data.alerts.map(a => <li key={a}>{a}</li>)}</ul>
      )}
      {data && data.groups.length === 0 && <p className="text-sm text-gray-500">No evaluated calls yet.</p>}
      {data && data.groups.length > 0 && (
        <table className="w-full text-left text-xs">
          <thead className="text-gray-500"><tr>
            <th className="p-1">Horizon</th><th className="p-1">Call</th><th className="p-1">AI score</th>
            <th className="p-1">Calls</th><th className="p-1">Direction right</th><th className="p-1">Hit target</th><th className="p-1">Hit stop</th>
          </tr></thead>
          <tbody>
            {data.groups.map(g => (
              <tr key={`${g.horizon}-${g.decision}-${g.band}`} className="border-t border-gray-100 dark:border-gray-800">
                <td className="p-1">{g.horizon}</td>
                <td className="p-1">{g.decision}</td>
                <td className="p-1">{g.band}</td>
                <td className="p-1">{g.n}</td>
                <td className="p-1">{pct(g.direction_accuracy)}</td>
                <td className="p-1">{pct(g.target_rate)}</td>
                <td className="p-1">{pct(g.stop_rate)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  )
}

function Bar({ used, limit }: { used: number; limit: number }) {
  const w = limit > 0 ? Math.min(100, (used / limit) * 100) : 0
  return (
    <div className="h-2 w-full rounded bg-gray-200 dark:bg-gray-800">
      <div className={`h-2 rounded ${w >= 100 ? 'bg-red-500' : 'bg-blue-500'}`} style={{ width: `${w}%` }} />
    </div>
  )
}

export function AllocationTab({ token }: { token: string }) {
  const [data, setData] = useState<Allocation | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => {
    getInsightsAllocation(token).then(setData).catch(e => setErr(e instanceof Error ? e.message : 'Failed to load'))
  }, [token])
  return (
    <Panel title="Capital allocation" note="Paper capital only. Shows where the simulated money sits and how much of each loss budget is used.">
      {err && <p className="text-sm text-red-600">{err}</p>}
      {!data && !err && <p className="text-sm text-gray-500">Loading…</p>}
      {data && (
        <div className="space-y-4 text-xs">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <div>Cash <b>₹{num(data.cash, 0)}</b></div>
            <div>Invested <b>₹{num(data.invested, 0)}</b> of ₹{num(data.max_exposure, 0)} ({num(data.exposure_used_pct, 1)}%)</div>
            <div>Open positions <b>{data.open_positions}</b> of {data.max_open_positions}</div>
            <div>Starting capital <b>₹{num(data.starting_capital, 0)}</b></div>
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <div>
              <div className="mb-1">Daily loss used ₹{num(data.loss_budgets.daily.used, 0)} of ₹{num(data.loss_budgets.daily.limit, 0)}</div>
              <Bar used={data.loss_budgets.daily.used} limit={data.loss_budgets.daily.limit} />
            </div>
            <div>
              <div className="mb-1">Weekly loss used ₹{num(data.loss_budgets.weekly.used, 0)} of ₹{num(data.loss_budgets.weekly.limit, 0)}</div>
              <Bar used={data.loss_budgets.weekly.used} limit={data.loss_budgets.weekly.limit} />
            </div>
          </div>
          {data.by_strategy.length === 0 ? (
            <p className="text-gray-500">No positions or closed trades yet.</p>
          ) : (
            <table className="w-full text-left">
              <thead className="text-gray-500"><tr>
                <th className="p-1">Strategy</th><th className="p-1">Open</th><th className="p-1">Invested</th>
                <th className="p-1">Share</th><th className="p-1">Closed</th><th className="p-1">Win rate</th><th className="p-1">Net P&amp;L</th>
              </tr></thead>
              <tbody>
                {data.by_strategy.map(s => (
                  <tr key={s.strategy} className="border-t border-gray-100 dark:border-gray-800">
                    <td className="p-1 font-medium">{s.strategy}</td>
                    <td className="p-1">{s.open_positions}</td>
                    <td className="p-1">₹{num(s.invested, 0)}</td>
                    <td className="p-1">{num(s.share_of_invested_pct, 1)}%</td>
                    <td className="p-1">{s.closed_trades}</td>
                    <td className="p-1">{s.win_rate === null ? '—' : pct(s.win_rate)}</td>
                    <td className={`p-1 ${s.net_pnl >= 0 ? 'text-green-700' : 'text-red-700'}`}>₹{num(s.net_pnl, 0)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </Panel>
  )
}

function Switch({ on, disabled, onChange }: { on: boolean; disabled: boolean; onChange: (next: boolean) => void }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      disabled={disabled}
      onClick={() => onChange(!on)}
      className={`relative inline-flex h-5 w-9 items-center rounded-full transition ${on ? 'bg-blue-600' : 'bg-gray-300'} ${disabled ? 'cursor-not-allowed opacity-40' : ''}`}
    >
      <span className={`inline-block h-4 w-4 transform rounded-full bg-white transition ${on ? 'translate-x-4' : 'translate-x-0.5'}`} />
    </button>
  )
}

export function OptimizerTab({ token, isAdmin }: { token: string; isAdmin: boolean }) {
  const [data, setData] = useState<Optimizer | null>(null)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState<string | null>(null)

  const load = useCallback(() => {
    getInsightsOptimizer(token).then(setData).catch(e => setErr(e instanceof Error ? e.message : 'Failed to load'))
  }, [token])
  useEffect(() => { load() }, [load])

  async function toggle(key: string, next: boolean) {
    setBusy(key); setErr('')
    try {
      await setInsightsSetting(token, key, next)
      load()
    } catch (e) {
      setErr(e instanceof Error ? e.message : 'Could not change the setting')
    } finally {
      setBusy(null)
    }
  }

  return (
    <Panel
      title="Optimizer"
      note="The optimizer suggests settings from past outcomes. A suggestion changes the engine only when its switch is on. Switching off returns the default. Paper trading only."
    >
      {err && <p className="mb-2 text-sm text-red-600">{err}</p>}
      {!data && !err && <p className="text-sm text-gray-500">Loading…</p>}
      {data && (
        <>
          <table className="w-full text-left text-xs">
            <thead className="text-gray-500"><tr>
              <th className="p-1">Setting</th><th className="p-1">Default</th><th className="p-1">Engine now</th>
              <th className="p-1">Suggestion</th><th className="p-1">Apply</th>
            </tr></thead>
            <tbody>
              {data.settings.map(s => {
                const canToggle = isAdmin && (s.applied || s.suggestion !== null) && busy === null
                return (
                  <tr key={s.key} className="border-t border-gray-100 align-top dark:border-gray-800">
                    <td className="p-1 font-medium">{s.label}</td>
                    <td className="p-1">{num(s.default, 2)}</td>
                    <td className="p-1">{num(s.current, 2)}{s.applied && <span className="ml-1 text-blue-700">(applied)</span>}</td>
                    <td className="p-1">
                      {s.suggestion ? (
                        <>
                          <div>Suggest <b>{num(s.suggestion.suggested, 2)}</b> <span className="text-gray-500">({s.suggestion.sample} samples)</span></div>
                          <div className="text-gray-500">{s.suggestion.reason}</div>
                        </>
                      ) : <span className="text-gray-500">No suggestion from current data</span>}
                    </td>
                    <td className="p-1">
                      <Switch on={s.applied} disabled={!canToggle || busy === s.key} onChange={next => toggle(s.key, next)} />
                      {!isAdmin && <div className="mt-1 text-gray-400">admin only</div>}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-gray-500">Window: last {data.window_days} days · minimum {data.min_sample} samples per suggestion</p>
        </>
      )}
    </Panel>
  )
}

export default function InsightsView() {
  const router = useRouter()
  const [token, setToken] = useState('')
  const [isAdmin, setIsAdmin] = useState(false)
  const [tab, setTab] = useState<Tab>('regime')
  const [loadedAt, setLoadedAt] = useState<string>('')

  // Deep link: /agentic-insights?tab=winrate opens that tab.
  useEffect(() => {
    const wanted = new URLSearchParams(window.location.search).get('tab')
    if (wanted && TABS.some(t => t.id === wanted)) setTab(wanted as Tab)
  }, [])

  useEffect(() => {
    const t = localStorage.getItem('mts_token')
    if (!t) { router.replace('/login'); return }
    setToken(t)
    setLoadedAt(stamp(new Date()))
    getMe(t).then(u => setIsAdmin(u.role === 'admin')).catch(() => setIsAdmin(false))
  }, [router])

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-950">
      <NavBar active="Insights" />
      <main className="mx-auto max-w-6xl space-y-4 p-4">
        <header className="flex items-center justify-between">
          <div>
            <h1 className="text-lg font-semibold">Agentic insights</h1>
            <p className="text-xs text-gray-500">Paper trading only · simulated results · page opened {loadedAt} IST</p>
          </div>
        </header>
        <nav className="flex flex-wrap gap-2">
          {TABS.map(t => (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`rounded-full px-3 py-1 text-xs ${tab === t.id ? 'bg-blue-600 text-white' : 'bg-white text-gray-700 dark:bg-gray-900 dark:text-gray-200'} border border-gray-200 dark:border-gray-800`}
            >
              {t.label}
            </button>
          ))}
        </nav>
        {token && tab === 'regime' && <RegimeTab token={token} />}
        {token && tab === 'mtf' && <MtfTab token={token} />}
        {token && tab === 'early' && <EarlyTab token={token} />}
        {token && tab === 'models' && <ModelsTab token={token} isAdmin={isAdmin} />}
        {token && tab === 'winrate' && <WinRateTab token={token} />}
        {token && tab === 'missed' && <MissedTab token={token} />}
        {token && tab === 'quality' && <QualityTab token={token} />}
        {token && tab === 'allocation' && <AllocationTab token={token} />}
        {token && tab === 'optimizer' && <OptimizerTab token={token} isAdmin={isAdmin} />}
      </main>
    </div>
  )
}
