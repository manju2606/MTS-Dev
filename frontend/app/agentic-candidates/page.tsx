'use client'

import { useEffect } from 'react'

// Candidates & Research now lives under Portfolio -> Agentic Paper Trading -> Scanner.
export default function CandidatesPage() {
  useEffect(() => { window.location.replace('/agentic-paper?tab=candidates') }, [])
  return <p className="p-4 text-sm text-gray-500">Opening Agentic Paper Trading…</p>
}
