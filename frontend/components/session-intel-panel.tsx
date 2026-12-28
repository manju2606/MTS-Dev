'use client'

import { useEffect, useState } from 'react'
import { getSessionIntel, type SessionIntel } from '@/lib/api'

const pct = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(2)}%`)
const tone = (v: number | null | undefined) => (v === null || v === undefined ? '' : v >= 0 ? 'text-emerald-600' : 'text-red-600')
const GAP_LABEL: Record<string, string> = { GAP_UP: 'Gap up', GAP_DOWN: 'Gap down', FLAT: 'Flat open' }
const CLOSE_LABEL: Record<string, string> = { CLOSE_NEAR_HIGH: 'Closed near the day high', CLOSE_NEAR_LOW: 'Closed near the day low', CLOSE_MID_RANGE: 'Closed mid-range' }
const BREADTH_LABEL: Record<string, string> = { BROAD_ADVANCE: 'Broad advance', BROAD_DECLINE: 'Broad decline', MIXED: 'Mixed' }

export function SessionIntelPanel({ token }: { token: string }) {
  const [data, setData] = useState<SessionIntel | null>(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    if (!token) return
    getSessionIntel(token).then(setData).catch(e => setErr(e instanceof Error ? e.message : 'Failed to load session data'))
  }, [token])

  if (err) return <p className="text-sm text-red-600">{err}</p>
  if (!data) return <p className="text-sm text-gray-500">Loading opening and closing data…</p>

  const o = data.opening
  const c = data.closing
  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
      <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
        <h2 className="text-sm font-semibold">Market opening</h2>
        {o.status !== 'ok' ? <p className="mt-2 text-xs text-gray-500">Opening data is unavailable right now.</p> : (
          <div className="mt-2 space-y-2 text-xs">
            <div>Nifty open <b>{o.open ?? '—'}</b> vs previous close <b>{o.previous_close ?? '—'}</b></div>
            <div>{o.gap?.type ? GAP_LABEL[o.gap.type] ?? o.gap.type : 'Gap unavailable'} <b className={tone(o.gap?.gap_pct)}>{pct(o.gap?.gap_pct)}</b>{o.gap?.large && <span className="text-amber-700"> · large gap, stops may fill far from the level</span>}</div>
            <div>Opening breadth: <b>{o.breadth?.label ? BREADTH_LABEL[o.breadth.label] ?? o.breadth.label : '—'}</b> {o.breadth?.advancing_pct !== undefined && <span className="text-gray-500">({o.breadth.advancing_pct}% rising)</span>}</div>
            <div>USD/INR futures <b>{o.usd_inr_futures ?? '—'}</b></div>
            <div className="pt-1">
              <div className="font-medium text-gray-500">Strongest at the open</div>
              {(o.top_indices ?? []).map(r => <div key={r.name ?? ''}>{r.name} <span className={tone(r.pct_change)}>{pct(r.pct_change)}</span></div>)}
              <div className="pt-1 font-medium text-gray-500">Weakest at the open</div>
              {(o.bottom_indices ?? []).map(r => <div key={r.name ?? ''}>{r.name} <span className={tone(r.pct_change)}>{pct(r.pct_change)}</span></div>)}
            </div>
            <p className="text-gray-400">{o.live ? 'Live' : 'Not live'}{o.as_of ? ` · ${o.as_of}` : ''}</p>
          </div>
        )}
      </section>

      <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
        <h2 className="text-sm font-semibold">Market close</h2>
        {c.status !== 'ok' ? <p className="mt-2 text-xs text-gray-500">Closing data is unavailable right now.</p> : (
          <div className="mt-2 space-y-2 text-xs">
            <div>Nifty close <b>{c.benchmark_close ?? '—'}</b> <span className={tone(c.change_pct)}>{pct(c.change_pct)}</span></div>
            <div>Day range {c.day_low ?? '—'} to {c.day_high ?? '—'}</div>
            <div>{c.close_location?.label ? CLOSE_LABEL[c.close_location.label] ?? c.close_location.label : 'Close position unavailable'}{c.close_location?.position_pct !== undefined && <span className="text-gray-500"> ({c.close_location.position_pct}% of range)</span>}</div>
            <div>Closing breadth: <b>{c.breadth?.label ? BREADTH_LABEL[c.breadth.label] ?? c.breadth.label : '—'}</b> {c.breadth?.advancing_pct !== undefined && <span className="text-gray-500">({c.breadth.advancing_pct}% rising)</span>}</div>
            <div>Sectors rose <b>{c.sectors_rose ?? '—'}</b> · fell <b>{c.sectors_fell ?? '—'}</b></div>
            {c.hero && <div>Sector hero: {c.hero.name} <span className={tone(c.hero.percChange)}>{pct(c.hero.percChange)}</span></div>}
            {c.villain && <div>Sector laggard: {c.villain.name} <span className={tone(c.villain.percChange)}>{pct(c.villain.percChange)}</span></div>}
            <div>VIX <b>{c.vix ?? '—'}</b> <span className={tone(c.vix_change_pct === null || c.vix_change_pct === undefined ? null : -c.vix_change_pct)}>{pct(c.vix_change_pct)}</span></div>
            <p className="text-gray-400">{c.final ? 'Final close' : 'Not final: still changing'}{c.as_of ? ` · ${c.as_of}` : ''}</p>
          </div>
        )}
      </section>
      <p className="text-xs text-gray-400 md:col-span-2">{data.note}</p>
    </div>
  )
}
