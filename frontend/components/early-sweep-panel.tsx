'use client'

import { useEffect, useState } from 'react'
import { getEarlyTop, type EarlyPick, type EarlyTop } from '@/lib/api'

function PickList({ title, picks, tone }: { title: string; picks: EarlyPick[]; tone: 'green' | 'red' }) {
  const toneClass = tone === 'green' ? 'text-green-700 dark:text-green-400' : 'text-red-700 dark:text-red-400'
  return (
    <div className="space-y-2 rounded-lg border border-gray-200 p-4 dark:border-gray-800">
      <div className={`text-sm font-semibold ${toneClass}`}>{title}</div>
      {picks.length === 0 && <div className="text-xs text-gray-500">No stocks in this direction right now.</div>}
      {picks.map(p => (
        <div key={p.symbol} className="space-y-1 border-t border-gray-100 pt-2 text-xs dark:border-gray-900">
          <div className="flex items-center justify-between">
            <span className="font-medium">{p.symbol}</span>
            <span className="text-gray-500">score {p.score ?? 'n/a'}</span>
          </div>
          <div className="text-gray-500">Confirm: {p.entry_confirmation ?? 'n/a'}</div>
          <div className="text-gray-500">Invalid: {p.invalidation ?? 'n/a'}</div>
        </div>
      ))}
    </div>
  )
}

export function EarlySweepPanel({ token }: { token: string }) {
  const [data, setData] = useState<EarlyTop | null>(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    if (!token) return
    getEarlyTop(token)
      .then(setData)
      .catch(e => setErr(e instanceof Error ? e.message : 'Failed to load early-opportunity radar'))
  }, [token])

  if (err) return <div className="text-sm text-red-600">{err}</div>
  if (!data) return <div className="text-sm text-gray-500">Loading early-opportunity radar…</div>
  if (!data.as_of) {
    return (
      <div className="rounded-lg border border-gray-200 p-4 text-sm text-gray-600 dark:border-gray-800">
        {data.note ?? 'No sweep yet. The radar runs hourly at :50 from 10:50 to 15:50 IST.'}
      </div>
    )
  }

  return (
    <div className="space-y-3">
      <div className="text-xs text-gray-500">
        {data.scored ?? 0} of {data.universe ?? 0} stocks scored · {data.bullish_count ?? 0} bullish ·{' '}
        {data.bearish_count ?? 0} bearish · as of {data.as_of.replace('T', ' ')} IST
        {data.not_finished ? ` · ${data.not_finished} not finished in time` : ''}
      </div>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <PickList title="Bullish" picks={data.bullish} tone="green" />
        <PickList title="Bearish (cannot be bought; shorts only for F&O stocks)" picks={data.bearish} tone="red" />
      </div>
    </div>
  )
}
