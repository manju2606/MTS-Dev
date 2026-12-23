import type { Metadata } from 'next'
import BtstIntelView from './btst-intel-view'

export const metadata: Metadata = { title: 'BTST Intelligence | MTS Pro' }

export default function BtstIntelPage() {
  return <BtstIntelView />
}
