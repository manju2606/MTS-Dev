import type { Metadata } from 'next'
import NseMcpView from './nse-mcp-view'

export const metadata: Metadata = { title: 'NSE MCP Dashboard | MTS Pro' }

export default function NseMcpPage() {
  return <NseMcpView />
}
