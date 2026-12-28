'use client'

import { useEffect } from 'react'

// BTST Intelligence now lives under Portfolio -> Agentic Paper Trading.
export default function BtstIntelPage() {
  useEffect(() => { window.location.replace('/agentic-paper?tab=btst') }, [])
  return <p className="p-4 text-sm text-gray-500">Opening Agentic Paper Trading…</p>
}
