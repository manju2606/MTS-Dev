import type { Metadata } from 'next'
import { SgltView } from './sglt-view'

export const metadata: Metadata = { title: 'SGLT — Stage-Gated Level Trading | MTS Pro' }

export default function SgltPage() {
  return <SgltView />
}
