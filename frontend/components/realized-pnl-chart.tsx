'use client'

import { useMemo, useState } from 'react'
import type { AgenticTrade } from '@/lib/api'

type Point = { t: number; cum: number; net: number; symbol: string }

const W = 720
const H = 280
const PAD = { left: 84, right: 16, top: 14, bottom: 30 }
const DATE_TICKS = 4

const inr = (v: number) => `₹${v.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
const signedInr = (v: number) => `${v > 0 ? '+' : ''}${inr(v)}`
const fmtDate = (t: number) =>
  new Date(t).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: '2-digit', timeZone: 'Asia/Kolkata' })
const fmtDateTime = (t: number) =>
  new Date(t).toLocaleString('en-IN', {
    day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false, timeZone: 'Asia/Kolkata',
  })

/** Round axis values to a 1, 2 or 5 step so the grid lines fall on clean numbers. */
export function niceTicks(min: number, max: number, target = 5): number[] {
  const span = max - min || 1
  const raw = span / target
  const mag = Math.pow(10, Math.floor(Math.log10(raw)))
  const norm = raw / mag
  const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10) * mag
  const lo = Math.floor(min / step) * step
  const hi = Math.ceil(max / step) * step
  const out: number[] = []
  for (let v = lo; v <= hi + step / 2; v += step) out.push(Math.round(v * 100) / 100)
  return out
}

/** Cumulative net P&L of closed trades, in close-time order. */
export function buildPoints(trades: AgenticTrade[]): Point[] {
  const closed = trades
    .filter(t => t.net_pnl !== null && t.closed_at)
    .sort((a, b) => new Date(a.closed_at).getTime() - new Date(b.closed_at).getTime())
  let cum = 0
  return closed.map(t => {
    cum += t.net_pnl ?? 0
    return { t: new Date(t.closed_at).getTime(), cum: Math.round(cum * 100) / 100, net: t.net_pnl ?? 0, symbol: t.symbol }
  })
}

export function RealizedPnlChart({ trades }: { trades: AgenticTrade[] }) {
  const points = useMemo(() => buildPoints(trades), [trades])
  const [hover, setHover] = useState<number | null>(null)

  if (points.length < 2) {
    return <p className="text-xs text-zinc-500">The cumulative P&amp;L chart appears after two closed trades.</p>
  }

  // The series starts at zero on the first trade's date, so the first move is visible.
  const series = [{ t: points[0].t, cum: 0 }, ...points]
  const ticks = niceTicks(Math.min(...series.map(s => s.cum)), Math.max(...series.map(s => s.cum)))
  const yMin = ticks[0]
  const yMax = ticks[ticks.length - 1]
  const tMin = points[0].t
  const tMax = points[points.length - 1].t
  const tSpan = tMax - tMin || 1
  const innerW = W - PAD.left - PAD.right
  const innerH = H - PAD.top - PAD.bottom
  const x = (t: number) => PAD.left + ((t - tMin) / tSpan) * innerW
  const y = (v: number) => PAD.top + (1 - (v - yMin) / (yMax - yMin || 1)) * innerH

  const line = series.map((s, i) => `${i === 0 ? 'M' : 'L'}${x(s.t).toFixed(1)},${y(s.cum).toFixed(1)}`).join(' ')
  const dateTicks = Array.from({ length: DATE_TICKS + 1 }, (_, i) => tMin + (i * tSpan) / DATE_TICKS)
  const total = points[points.length - 1].cum
  const lineColor = total >= 0 ? '#10b981' : '#ef4444'

  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect()
    const px = ((e.clientX - rect.left) / rect.width) * W
    let best = 0
    let bestDist = Infinity
    points.forEach((p, i) => {
      const d = Math.abs(x(p.t) - px)
      if (d < bestDist) { bestDist = d; best = i }
    })
    setHover(best)
  }

  const current = hover !== null ? points[hover] : null

  return (
    <div className="rounded-xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-sm font-semibold text-zinc-900 dark:text-zinc-50">Cumulative realized P&amp;L</p>
          <p className="text-xs text-zinc-500">Net of fees, by close time (IST)</p>
        </div>
        <div className="text-right">
          <p className={`text-lg font-semibold ${total >= 0 ? 'text-emerald-600' : 'text-red-500'}`}>{signedInr(total)}</p>
          <p className="text-xs text-zinc-500">{points.length} closed trades</p>
        </div>
      </div>
      <p className="mt-2 h-4 text-xs text-zinc-500">
        {current
          ? `${fmtDateTime(current.t)} · ${current.symbol} · net ${signedInr(current.net)} · cumulative ${signedInr(current.cum)}`
          : 'Hover the chart to see a trade.'}
      </p>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full"
        onMouseMove={onMove}
        onMouseLeave={() => setHover(null)}
        role="img"
        aria-label="Cumulative realized profit and loss"
      >
        {ticks.map(v => (
          <g key={`y${v}`}>
            <line
              x1={PAD.left} x2={W - PAD.right} y1={y(v)} y2={y(v)}
              className={v === 0 ? 'stroke-zinc-400' : 'stroke-zinc-200 dark:stroke-zinc-700'}
              strokeWidth={v === 0 ? 1.5 : 1}
            />
            <text x={PAD.left - 8} y={y(v) + 4} textAnchor="end" className="fill-zinc-500 text-[11px]">
              {inr(v)}
            </text>
          </g>
        ))}
        {dateTicks.map((t, i) => (
          <g key={`x${i}`}>
            <line x1={x(t)} x2={x(t)} y1={PAD.top} y2={H - PAD.bottom} className="stroke-zinc-100 dark:stroke-zinc-800" strokeWidth={1} />
            <text
              x={x(t)}
              y={H - 8}
              textAnchor={i === 0 ? 'start' : i === DATE_TICKS ? 'end' : 'middle'}
              className="fill-zinc-500 text-[11px]"
            >
              {fmtDate(t)}
            </text>
          </g>
        ))}
        <path d={line} fill="none" stroke={lineColor} strokeWidth={2} />
        {points.map((p, i) => (
          <circle
            key={`${p.t}-${i}`}
            cx={x(p.t)}
            cy={y(p.cum)}
            r={hover === i ? 5 : 3}
            className={p.net >= 0 ? 'fill-emerald-500' : 'fill-red-500'}
          />
        ))}
        {current && (
          <line x1={x(current.t)} x2={x(current.t)} y1={PAD.top} y2={H - PAD.bottom} className="stroke-zinc-500" strokeDasharray="3 3" />
        )}
      </svg>
    </div>
  )
}
