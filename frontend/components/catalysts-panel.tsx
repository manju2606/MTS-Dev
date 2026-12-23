'use client'

import { useEffect, useState } from 'react'
import { getCatalysts, type Catalysts } from '@/lib/api'

const KIND_LABEL: Record<string, string> = { DIVIDEND: 'Dividend', BONUS: 'Bonus', SPLIT: 'Split', RIGHTS: 'Rights', DEMERGER: 'Demerger', OTHER: 'Other' }

export function CatalystsPanel({ token }: { token: string }) {
  const [data, setData] = useState<Catalysts | null>(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    if (!token) return
    getCatalysts(token).then(setData).catch(e => setErr(e instanceof Error ? e.message : 'Failed to load catalysts'))
  }, [token])

  if (err) return <p className="text-sm text-red-600">{err}</p>
  if (!data) return <p className="text-sm text-gray-500">Loading corporate events…</p>

  return (
    <div className="space-y-4">
      <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
        <h2 className="text-sm font-semibold">Corporate events (ex-dates)</h2>
        <p className="mt-1 text-xs text-gray-500">
          From NSE corporate actions for {data.stocks_checked} stocks, from 7 days ago to 30 days ahead. {data.scheduled_counts.upcoming} upcoming, {data.scheduled_counts.recent} recent.
        </p>
        {data.scheduled.length === 0 ? (
          <p className="mt-3 text-xs text-gray-500">No corporate events in this window.</p>
        ) : (
          <table className="mt-3 w-full text-left text-xs">
            <thead className="text-gray-500">
              <tr><th className="p-1">Ex-date</th><th className="p-1">Symbol</th><th className="p-1">Type</th><th className="p-1">Detail</th><th className="p-1">Timing</th></tr>
            </thead>
            <tbody>
              {data.scheduled.map((e, i) => (
                <tr key={`${e.symbol}-${e.ex_date}-${i}`} className="border-t border-gray-100 dark:border-gray-800">
                  <td className="p-1">{e.ex_date}</td>
                  <td className="p-1 font-medium">{e.symbol}</td>
                  <td className="p-1">{KIND_LABEL[e.kind] ?? e.kind}</td>
                  <td className="p-1">{e.purpose ?? '—'}</td>
                  <td className="p-1">{e.timing === 'UPCOMING' ? 'Upcoming' : 'Recent'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {data.stocks_unavailable.length > 0 && (
          <p className="mt-2 text-xs text-amber-700">Not checked (NSE did not answer): {data.stocks_unavailable.join(', ')}</p>
        )}
        <p className="mt-2 text-xs text-gray-400">{data.note}</p>
      </section>

      <section className="rounded-xl border border-amber-200 bg-amber-50 p-4 dark:border-amber-900 dark:bg-amber-950">
        <h2 className="text-sm font-semibold text-amber-900 dark:text-amber-200">News</h2>
        <p className="mt-1 text-xs text-amber-800 dark:text-amber-300">{data.news.note}</p>
      </section>
    </div>
  )
}
