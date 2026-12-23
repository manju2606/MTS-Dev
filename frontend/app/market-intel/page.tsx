import type { Metadata } from 'next'
import MarketIntelView from './market-intel-view'

export const metadata: Metadata = { title: 'Market Intelligence | MTS Pro' }

export default function MarketIntelPage() {
  return <MarketIntelView />
}
