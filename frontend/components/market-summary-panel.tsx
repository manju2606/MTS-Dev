'use client'

import { useEffect, useState } from 'react'
import { getMarketSummaries, type MarketSummary } from '@/lib/api'

const hhmm = (iso: string) =>
  new Date(iso).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: false })

function Chip({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-gray-200 p-3 dark:border-gray-800">
      <div className="text-xs text-gray-500">{label}</div>
      <div className="text-base font-semibold">{value}</div>
    </div>
  )
}

function SummaryCard({ s, latest }: { s: MarketSummary; latest: boolean }) {
  return (
    <div className="space-y-3 rounded-lg border border-gray-200 p-4 dark:border-gray-800">
      <div className="flex items-center justify-between">
        <div className="text-sm font-medium">{hhmm(s.logged_at)} IST</div>
        {latest && <span className="text-xs text-gray-500">Latest</span>}
      </div>
      <p className="text-sm font-semibold">{s.headline}</p>
      <ul className="list-disc space-y-1 pl-5 text-sm">
        {s.points.slice(1).map((p, i) => (
          <li key={i}>{p}</li>
        ))}
      </ul>
      {s.watch.length > 0 && (
        <div>
          <div className="mb-1 text-xs text-gray-500">Stocks to watch (biggest moves)</div>
          <div className="flex flex-wrap gap-2">
            {s.watch.map(w => (
              <span key={w.symbol} className="rounded border border-gray-300 px-2 py-1 text-xs dark:border-gray-700">
                {w.symbol} {w.move_pct.toFixed(2)}%
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

export function MarketSummaryPanel({ token }: { token: string }) {
  const [rows, setRows] = useState<MarketSummary[] | null>(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    if (!token) return
    getMarketSummaries(token)
      .then(setRows)
      .catch(e => setErr(e instanceof Error ? e.message : 'Failed to load market summary'))
  }, [token])

  if (err) return <div className="text-sm text-red-600">{err}</div>
  if (rows === null) return <div className="text-sm text-gray-500">Loading market summary…</div>
  if (rows.length === 0) {
    return (
      <div className="rounded-lg border border-gray-200 p-4 text-sm text-gray-600 dark:border-gray-800">
        No summary yet today. A summary is written every hour from 09:00 to 16:00 IST on trading days.
      </div>
    )
  }

  const latest = rows[0]
  const statusLabel = `${latest.status.session} · engine ${latest.status.engine}`

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Chip label="Market status" value={latest.status.session} />
        <Chip label="Engine" value={latest.status.engine} />
        <Chip label="Breadth" value={latest.breadth ? `${latest.breadth.advances} up / ${latest.breadth.declines} down` : 'n/a'} />
        <Chip label="India VIX" value={latest.vix?.last != null ? String(latest.vix.last) : 'n/a'} />
      </div>
      <div className="text-xs text-gray-500">Last update {hhmm(latest.logged_at)} IST · {statusLabel}</div>
      {rows.map((s, i) => (
        <SummaryCard key={s.logged_at} s={s} latest={i === 0} />
      ))}
    </div>
  )
}
