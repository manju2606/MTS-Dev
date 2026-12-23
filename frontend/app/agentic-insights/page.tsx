'use client'

import { useEffect } from 'react'

// Insights now lives under Portfolio -> Agentic Paper Trading. Old links keep working.
const RENAMED: Record<string, string> = { regime: 'market' }

export default function InsightsPage() {
  useEffect(() => {
    const raw = new URLSearchParams(window.location.search).get('tab') ?? 'winrate'
    window.location.replace(`/agentic-paper?tab=${encodeURIComponent(RENAMED[raw] ?? raw)}`)
  }, [])
  return <p className="p-4 text-sm text-gray-500">Opening Agentic Paper Trading…</p>
}
