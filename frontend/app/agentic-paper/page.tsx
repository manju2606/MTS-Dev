import type { Metadata } from 'next'
import AgenticPaperView from './agentic-paper-view'

export const metadata: Metadata = { title: 'Agentic Paper Trading | MTS Pro' }

export default function AgenticPaperPage() {
  return <AgenticPaperView />
}
