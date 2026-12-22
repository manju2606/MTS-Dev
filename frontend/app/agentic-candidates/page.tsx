import type { Metadata } from 'next'
import CandidatesView from './agentic-candidates-view'

export const metadata: Metadata = { title: 'Candidates & Research | MTS Pro' }

export default function CandidatesPage() {
  return <CandidatesView />
}
