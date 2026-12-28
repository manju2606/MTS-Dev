'use client'

import { useEffect } from 'react'

// Market Intelligence now lives under Portfolio -> Agentic Paper Trading.
export default function MarketIntelPage() {
  useEffect(() => { window.location.replace('/agentic-paper?tab=market') }, [])
  return <p className="p-4 text-sm text-gray-500">Opening Agentic Paper Trading…</p>
}
