'use client'

import { useEffect, useState } from 'react'
import { getMtfTop, type MtfPick, type MtfTop } from '@/lib/api'

const TF_ORDER = ['1W', '1D', '1H', '15m', '5m']

const labelClass = (label: string | null) =>
  label === 'bullish'
    ? 'text-green-700 dark:text-green-400'
    : label === 'bearish'
      ? 'text-red-700 dark:text-red-400'
      : 'text-gray-600 dark:text-gray-400'

function TimeframeGrid({ pick }: { pick: MtfPick }) {
  return (
    <div className="grid grid-cols-5 gap-2 text-xs">
      {TF_ORDER.map(tf => {
        const info = pick.timeframes[tf]
        return (
          <div key={tf} className="rounded border border-gray-200 p-2 dark:border-gray-800">
            <div className="text-gray-500">{tf}</div>
            <div className="font-medium">{info?.trend ?? 'n/a'}</div>
            <div className="text-gray-500">score {info?.score ?? 'n/a'}</div>
            <div className="text-gray-500">{info?.breakout ?? ''}</div>
          </div>
        )
      })}
    </div>
  )
}

export function MtfTop3Panel({ token }: { token: string }) {
  const [data, setData] = useState<MtfTop | null>(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    if (!token) return
    getMtfTop(token)
      .then(setData)
      .catch(e => setErr(e instanceof Error ? e.message : 'Failed to load multi-timeframe picks'))
  }, [token])

  if (err) return <div className="text-sm text-red-600">{err}</div>
  if (!data) return <div className="text-sm text-gray-500">Loading top picks…</div>
  if (data.top.length === 0) {
    return (
      <div className="rounded-lg border border-gray-200 p-4 text-sm text-gray-600 dark:border-gray-800">
        {data.note ?? 'No sweep yet. The sweep runs hourly at :40 from 10:40 to 15:40 IST.'}
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="text-xs text-gray-500">
        Top 3 by multi-timeframe alignment · {data.scored ?? 0} of {data.universe ?? 0} stocks scored
        {data.not_finished ? ` · ${data.not_finished} not finished in time` : ''}
        {data.as_of ? ` · as of ${data.as_of.replace('T', ' ')} IST` : ''}
      </div>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
        {data.top.map((p, i) => (
          <div key={p.symbol} className="space-y-3 rounded-lg border border-gray-200 p-4 dark:border-gray-800">
            <div className="flex items-center justify-between">
              <div className="text-base font-semibold">
                #{i + 1} {p.symbol}
              </div>
              <div className={`text-sm font-medium ${labelClass(p.label)}`}>
                {p.label ?? 'n/a'} · {p.alignment_score ?? 'n/a'}
              </div>
            </div>
            <TimeframeGrid pick={p} />
            {p.incomplete && (
              <div className="text-xs text-gray-500">
                Missing timeframes: {p.excluded_timeframes.join(', ')}
              </div>
            )}
          </div>
        ))}
      </div>
      {data.top.some(p => p.label !== 'bullish') && (
        <div className="text-xs text-gray-500">
          Not every pick is bullish today. Bearish or mixed picks cannot be traded long.
        </div>
      )}
    </div>
  )
}
