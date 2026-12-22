import type { Metadata } from 'next'
import InsightsView from './agentic-insights-view'

export const metadata: Metadata = { title: 'Insights | MTS Pro' }

export default function InsightsPage() {
  return <InsightsView />
}
