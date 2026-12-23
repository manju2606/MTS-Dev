import type { Metadata } from 'next'
import MtsProView from './mts-pro-view'

export const metadata: Metadata = { title: 'MTS PRO | MTS Pro' }

export default function MtsProPage() {
  return <MtsProView />
}
