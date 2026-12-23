'use client'

import { useEffect, useState } from 'react'
import { getGlobalMarkets, type GlobalMarkets } from '@/lib/api'

const pct = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${v > 0 ? '+' : ''}${v.toFixed(2)}%`)
const tone = (v: number | null | undefined) => (v === null || v === undefined ? 'text-gray-400' : v >= 0 ? 'text-emerald-600' : 'text-red-600')

export function GlobalMarketsPanel({ token }: { token: string }) {
  const [data, setData] = useState<GlobalMarkets | null>(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    if (!token) return
    getGlobalMarkets(token).then(setData).catch(e => setErr(e instanceof Error ? e.message : 'Failed to load global markets'))
  }, [token])

  if (err) return <p className="text-sm text-red-600">{err}</p>
  if (!data) return <p className="text-sm text-gray-500">Loading global markets…</p>

  const groups = Object.entries(data.index_groups)
  return (
    <div className="space-y-4">
      <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
        <h2 className="text-sm font-semibold">Global indices</h2>
        {groups.length === 0 ? (
          <p className="mt-2 text-xs text-gray-500">Global index quotes are unavailable right now.</p>
        ) : (
          <div className="mt-3 grid grid-cols-1 gap-4 md:grid-cols-2">
            {groups.map(([region, rows]) => (
              <div key={region}>
                <div className="mb-1 text-xs font-medium uppercase text-gray-500">{region}</div>
                <table className="w-full text-left text-xs">
                  <tbody>
                    {rows.map(r => (
                      <tr key={r.name ?? region} className="border-t border-gray-100 dark:border-gray-800">
                        <td className="p-1">{r.name}</td>
                        <td className="p-1">{r.price ?? '—'}</td>
                        <td className={`p-1 ${tone(r.change_pct)}`}>{pct(r.change_pct)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="rounded-xl border border-gray-200 bg-white p-4 dark:border-gray-800 dark:bg-gray-900">
        <h2 className="text-sm font-semibold">Currency and commodities</h2>
        <table className="mt-3 w-full text-left text-xs">
          <tbody>
            {data.commodities.map(c => (
              <tr key={c.key} className="border-t border-gray-100 dark:border-gray-800">
                <td className="p-1">{c.name}</td>
                <td className="p-1 text-gray-500">{c.kind}</td>
                <td className="p-1">{c.price ?? 'unavailable'}</td>
                <td className={`p-1 ${tone(c.change_pct)}`}>{pct(c.change_pct)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="rounded-xl border border-amber-200 bg-amber-50 p-4 dark:border-amber-900 dark:bg-amber-950">
        <h2 className="text-sm font-semibold text-amber-900 dark:text-amber-200">Not available from connected sources</h2>
        <p className="mt-1 text-xs text-amber-800 dark:text-amber-300">These are not estimated. Each needs an official or licensed feed.</p>
        <table className="mt-3 w-full text-left text-xs">
          <tbody>
            {data.not_available.map(n => (
              <tr key={n.item} className="border-t border-amber-100 dark:border-amber-900">
                <td className="p-1 font-medium">{n.item}</td>
                <td className="p-1 text-amber-900 dark:text-amber-200">{n.reason}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <p className="text-xs text-gray-400">{data.note}</p>
    </div>
  )
}
