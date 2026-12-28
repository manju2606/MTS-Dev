const BASE = process.env.NEXT_PUBLIC_API_URL ?? ''

export type User = {
  id: string
  email: string
  full_name: string
  role: string
  subscription_tier: 'free' | 'basic' | 'pro'
  email_verified: boolean
}

export type Watchlist = {
  id: string
  user_id: string
  name: string
  created_at: string
}

export type WatchlistItem = {
  id: string
  user_id: string
  watchlist_id: string | null
  symbol: string
  exchange: string
  added_at: string
}

export type Quote = {
  symbol: string
  price: number
  change: number
  change_pct: number
  volume: number
  day_high: number
  day_low: number
  prev_close: number
  exchange: string
}

export type Trade = {
  id: string
  user_id: string
  symbol: string
  exchange: string
  signal: 'BUY' | 'SELL'
  entry_price: number
  stop_loss: number
  target: number
  quantity: number
  mode: 'paper' | 'live'
  status: 'pending' | 'open' | 'closed' | 'cancelled'
  opened_at: string | null
  closed_at: string | null
  exit_price: number | null
  ai_confidence: number | null
  ai_explanation: string | null
  created_at: string
  risk_reward_ratio: number
  pnl: number | null
}

export type PlaceTradeBody = {
  symbol: string
  signal: 'BUY' | 'SELL'
  stop_loss: number
  target: number
  quantity: number
  limit_price?: number
}

export type AIRecommendation = {
  id: string
  symbol: string
  signal: 'BUY' | 'SELL' | 'HOLD'
  confidence: number
  entry_price: number
  stop_loss: number
  target: number
  risk_reward_ratio: number
  holding_period: string
  explanation: string
  engine: 'local' | 'claude'
  generated_at: string
}

export type RiskCheckResult = {
  passed: boolean
  violations: string[]
  max_quantity: number | null
}

export type RiskConfig = {
  capital: number
  max_position_pct: number
  max_daily_loss_pct: number
  max_drawdown_pct: number
  min_risk_reward: number
  max_stop_pct: number
}

export type RiskStatus = {
  open_trades: number
  circuit_breaker_active: boolean
  daily_pnl: number
}

export type BacktestTrade = {
  date_in: string
  date_out: string
  signal: string
  entry: number
  exit: number
  pnl: number
  pnl_pct: number
}

export type BacktestResult = {
  symbol: string
  strategy: string
  period: string
  start_date: string
  end_date: string
  total_return_pct: number
  max_drawdown_pct: number
  win_rate_pct: number
  total_trades: number
  sharpe_ratio: number
  trades: BacktestTrade[]
  equity_curve: { date: string; value: number }[]
}

// Phase 3 — Broker & Live Trading
export type BrokerStatus = {
  broker: string
  connected: boolean
  note?: string
}

export type LiveOrder = {
  id: string
  user_id: string
  symbol: string
  exchange: string
  signal: string
  quantity: number
  order_type: string
  broker: string
  broker_order_id: string | null
  status: string
  price: number | null
  fill_price: number | null
  fill_time: string | null
  created_at: string
}

export type LivePosition = {
  symbol: string
  exchange: string
  signal: string
  quantity: number
  avg_price: number
  ltp?: number
  pnl?: number
  pnl_pct?: number
}

export type BrokerPosition = {
  symbol: string
  qty: number
  avg_price: number
  broker: string
  exchange: string
}

// Phase 4 — ML & Admin
export type MLPrediction = {
  symbol: string
  prediction: 'UP' | 'DOWN'
  probability: number
  feature_importances: Record<string, number>
  training_samples: number
  accuracy_cv: number
}

export type AdminUser = {
  id: string
  email: string
  full_name: string
  role: string
  is_active: boolean
  created_at: string
}

export type AdminStats = {
  total_users: number
  active_users: number
  total_trades: number
  open_trades: number
  users_by_role: Record<string, number>
}

export type EmailRecipient = {
  id: string
  email: string
  label: string
  active: boolean
  added_at: string
}

export type SentimentTag = { label: string; color: string }

export type PulseCard = {
  symbol: string
  sector: string
  name: string
  price: number
  change_pct: number
  volume: number
  week52_high: number
  week52_low: number
  sma20: number
  sma50: number
  rsi: number
  momentum_score: number
  value_score: number
  combined_score: number
  signal: string
  ai_confidence: number
  entry_price: number
  stop_loss: number
  target: number
  risk_reward_ratio: number
  holding_period: string
  explanation: string
  engine: string
  sentiment_tags: SentimentTag[]
}

export type MarketOverview = {
  scanned: number
  bullish: number
  bearish: number
  neutral: number
  bullish_pct: number
  bearish_pct: number
  sector_sentiment: Record<string, string>
}

export type MarketPulseResult = {
  overview: MarketOverview
  buy_picks: PulseCard[]
  sell_picks: PulseCard[]
}

export type ScanResult = {
  symbol: string
  name: string
  price: number
  change_pct: number
  volume: number
  day_high: number
  day_low: number
  week52_high: number
  week52_low: number
  sma20: number
  sma50: number
  rsi: number
  momentum_score: number
  value_score: number
  combined_score: number
  signal: string
  rationale: string[]
}

function authHeaders(token: string): Record<string, string> {
  return { Authorization: `Bearer ${token}` }
}

export async function login(email: string, password: string) {
  const res = await fetch(`${BASE}/api/v1/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error((body as { detail?: string }).detail ?? 'Invalid email or password')
  }
  return res.json() as Promise<{ access_token: string; token_type: string; refresh_token?: string }>
}

export class ApiError extends Error {
  status: number
  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

export async function getMe(token: string): Promise<User> {
  const res = await fetch(`${BASE}/api/v1/auth/me`, {
    headers: authHeaders(token),
  })
  if (!res.ok) throw new ApiError('Unauthorized', res.status)
  return res.json()
}

// ── Multi-watchlist ────────────────────────────────────────────────────────

export async function listWatchlists(token: string): Promise<Watchlist[]> {
  const res = await fetch(`${BASE}/api/v1/scanner/watchlists`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch watchlists')
  return res.json()
}

export async function createWatchlist(token: string, name: string): Promise<Watchlist> {
  const res = await fetch(`${BASE}/api/v1/scanner/watchlists`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to create watchlist')
  }
  return res.json()
}

export async function renameWatchlist(token: string, id: string, name: string): Promise<Watchlist> {
  const res = await fetch(`${BASE}/api/v1/scanner/watchlists/${id}`, {
    method: 'PATCH',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to rename watchlist')
  }
  return res.json()
}

export async function deleteWatchlist(token: string, id: string): Promise<void> {
  const res = await fetch(`${BASE}/api/v1/scanner/watchlists/${id}`, {
    method: 'DELETE',
    headers: authHeaders(token),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to delete watchlist')
  }
}

export type WatchlistPosition = {
  status: 'OPEN' | 'CLOSED'
  quantity: number
  avg_price: number
  ltp: number | null
  invested: number
  unrealized_pnl: number | null
  realized_pnl: number
  total_pnl: number
  total_pnl_pct: number | null
  opened_at: string | null
}

export type WatchlistQuote = {
  symbol: string
  display_symbol: string
  // Trade position from filled live orders; null when the stock was never traded.
  position?: WatchlistPosition | null
  company_name: string
  exchange: string
  sector: string
  market_cap_category: string
  index_membership: string[]
  // Price action
  ltp: number
  prev_close: number
  change: number
  change_pct: number
  open: number
  day_high: number
  day_low: number
  vwap: number
  atp: number
  // Volume
  volume: number
  avg_volume: number
  vol_ratio: number
  // 52W
  week52_high: number
  week52_low: number
  pct_from_52w_high: number
  pct_from_52w_low: number
  // Trend / MA
  sma20: number
  sma50: number
  sma200: number
  above_sma20: boolean | null
  above_sma50: boolean | null
  above_sma200: boolean | null
  trend: 'BULLISH' | 'BEARISH' | 'MIXED'
  // Technical
  rsi: number
  macd: number
  macd_signal: number
  macd_hist: number
  bb_upper: number
  bb_mid: number
  bb_lower: number
  error: string | null
}

export async function getQuoteDetail(token: string, symbol: string): Promise<WatchlistQuote> {
  const res = await fetch(`${BASE}/api/v1/scanner/quote-detail/${encodeURIComponent(symbol)}`, {
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function getWatchlistQuotes(token: string, watchlistId: string): Promise<WatchlistQuote[]> {
  const res = await fetch(`${BASE}/api/v1/scanner/watchlists/${watchlistId}/quotes`, {
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error('Failed to fetch watchlist quotes')
  return res.json()
}

export async function getWatchlistItems(token: string, watchlistId: string): Promise<WatchlistItem[]> {
  const res = await fetch(`${BASE}/api/v1/scanner/watchlists/${watchlistId}/items`, {
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error('Failed to fetch items')
  return res.json()
}

export async function addItemToWatchlist(
  token: string,
  watchlistId: string,
  symbol: string,
): Promise<WatchlistItem> {
  const res = await fetch(`${BASE}/api/v1/scanner/watchlists/${watchlistId}/items`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ symbol }),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to add symbol')
  }
  return res.json()
}

export async function removeItemFromWatchlist(
  token: string,
  watchlistId: string,
  symbol: string,
): Promise<void> {
  const res = await fetch(
    `${BASE}/api/v1/scanner/watchlists/${watchlistId}/items/${encodeURIComponent(symbol)}`,
    { method: 'DELETE', headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to remove symbol')
  }
}

export async function seedWatchlistDefaults(
  token: string,
  watchlistId: string,
): Promise<{ added: number }> {
  const res = await fetch(`${BASE}/api/v1/scanner/watchlists/${watchlistId}/seed-defaults`, {
    method: 'POST',
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error('Failed to seed defaults')
  return res.json()
}

// ── Portfolio ──────────────────────────────────────────────────────────────

export type PortfolioSummary = {
  total_invested: number
  unrealized_pnl: number
  realized_pnl: number
  total_pnl: number
  open_positions: number
  closed_trades: number
  total_trades: number
  winners: number
  losers: number
  win_rate: number
}

export type PortfolioPosition = {
  id: string
  symbol: string
  exchange: string
  signal: 'BUY' | 'SELL'
  quantity: number
  entry_price: number
  current_price: number
  stop_loss: number
  target: number
  invested: number
  unrealized_pnl: number
  unrealized_pnl_pct: number
  days_held: number
  ai_confidence: number | null
  opened_at: string | null
}

export type PortfolioClosedTrade = {
  id: string
  symbol: string
  exchange: string
  signal: 'BUY' | 'SELL'
  quantity: number
  entry_price: number
  exit_price: number | null
  pnl: number
  pnl_pct: number
  days_held: number
  closed_at: string | null
}

export type EquityPoint = { time: number; value: number }

export type PortfolioData = {
  summary: PortfolioSummary
  positions: PortfolioPosition[]
  closed_trades: PortfolioClosedTrade[]
  equity_curve: EquityPoint[]
  sector_allocation: Record<string, number>
}

export async function getPortfolio(token: string): Promise<PortfolioData> {
  const res = await fetch(`${BASE}/api/v1/portfolio/summary`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch portfolio')
  return res.json()
}

// ── Portfolio Assistant ─────────────────────────────────────────────────────

export type Holding = {
  id: string
  symbol: string
  name: string
  qty: number
  avg_price: number
  current_price: number
  invested: number
  current_value: number
  pnl: number
  pnl_pct: number
  sector: string
  recommendation: 'BUY' | 'HOLD' | 'SELL' | 'ADD' | 'REVIEW'
  rec_reason: string
  ai_score: number | null
  ai_signal: string | null
  ai_confidence: number | null
  ai_stop_loss: number | null
  ai_targets: number[]
  buy_date: string | null
}

export type AssistantSummary = {
  total_invested: number
  current_value: number
  total_pnl: number
  total_pnl_pct: number
  holdings_count: number
  winners: number
  losers: number
  win_rate: number
  health_score: number
  diversification_score: number
}

export type AssistantAlert = {
  symbol: string
  type: 'LOSS' | 'TARGET'
  severity: 'high' | 'medium'
  message: string
}

export type SizingRow = {
  symbol: string
  weight_pct: number
  flag: 'OVERWEIGHT' | 'OK' | 'UNDERWEIGHT'
  invested: number
}

export type AssistantAnalysis = {
  holdings: Holding[]
  summary: AssistantSummary
  sector_allocation: Record<string, number>
  alerts: AssistantAlert[]
  risk: {
    level: string
    worst_position_pct: number
    best_position_pct: number
    portfolio_volatility: number
    concentration_risk: number
  }
  sizing: SizingRow[]
}

// ── Portfolio (multi-portfolio) ────────────────────────────────────────────────

export type Portfolio = {
  id: string
  portfolio_id: string
  name: string
  created_at: string
  holdings_count: number
}

export async function listPortfolios(token: string): Promise<Portfolio[]> {
  const res = await fetch(`${BASE}/api/v1/portfolio/holdings/portfolios`, { headers: authHeaders(token) })
  if (!res.ok) return []
  return res.json()
}

export async function createPortfolio(token: string, name: string): Promise<Portfolio> {
  const res = await fetch(`${BASE}/api/v1/portfolio/holdings/portfolios`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  })
  if (!res.ok) { const e = await res.json().catch(() => ({})); throw new Error((e as { detail?: string }).detail || 'Failed to create portfolio') }
  return res.json()
}

export async function renamePortfolio(token: string, portfolioId: string, name: string): Promise<void> {
  const res = await fetch(`${BASE}/api/v1/portfolio/holdings/portfolios/${encodeURIComponent(portfolioId)}`, {
    method: 'PATCH', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  })
  if (!res.ok) { const e = await res.json().catch(() => ({})); throw new Error((e as { detail?: string }).detail || 'Failed to rename') }
}

export async function deletePortfolio(token: string, portfolioId: string): Promise<void> {
  await fetch(`${BASE}/api/v1/portfolio/holdings/portfolios/${encodeURIComponent(portfolioId)}`, {
    method: 'DELETE', headers: authHeaders(token),
  })
}

export async function getAssistantAnalysis(token: string, portfolioId = 'default'): Promise<AssistantAnalysis> {
  const res = await fetch(
    `${BASE}/api/v1/portfolio/assistant/analysis?portfolio_id=${encodeURIComponent(portfolioId)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) throw new Error('Failed to fetch assistant analysis')
  return res.json()
}

export async function listHoldings(token: string, portfolioId = 'default'): Promise<Holding[]> {
  const res = await fetch(
    `${BASE}/api/v1/portfolio/holdings?portfolio_id=${encodeURIComponent(portfolioId)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) return []
  return res.json()
}

export async function addHolding(token: string, body: {
  symbol: string; name?: string; qty: number; avg_price: number; buy_date?: string; sector?: string; portfolio_id?: string
}): Promise<Holding> {
  const res = await fetch(`${BASE}/api/v1/portfolio/holdings`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) { const e = await res.json().catch(() => ({})); throw new Error((e as { detail?: string }).detail || 'Failed to add holding') }
  return res.json()
}

export async function deleteHolding(token: string, id: string): Promise<void> {
  await fetch(`${BASE}/api/v1/portfolio/holdings/${id}`, { method: 'DELETE', headers: authHeaders(token) })
}

export async function updateHolding(token: string, id: string, qty: number, avg_price: number): Promise<void> {
  await fetch(`${BASE}/api/v1/portfolio/holdings/${id}`, {
    method: 'PUT', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ qty, avg_price }),
  })
}

export async function importHoldings(token: string, rows: {
  symbol: string; name?: string; qty: number; avg_price: number; buy_date?: string
}[], portfolioId = 'default'): Promise<{ imported: number }> {
  const res = await fetch(`${BASE}/api/v1/portfolio/holdings/import`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ rows, portfolio_id: portfolioId }),
  })
  if (!res.ok) throw new Error('Import failed')
  return res.json()
}

export async function askAssistant(token: string, question: string, portfolioId = 'default'): Promise<{ answer: string; sources: string[] }> {
  const res = await fetch(`${BASE}/api/v1/portfolio/assistant/chat`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, portfolio_id: portfolioId }),
  })
  if (!res.ok) throw new Error('Chat failed')
  return res.json()
}

export type FundamentalRow = {
  symbol: string; raw_symbol: string; name: string; sector: string; industry: string
  market_cap: number | null; pe_ratio: number | null; pb_ratio: number | null
  roe: number | null; eps: number | null; beta: number | null; dividend_yield: number | null
  week52_high: number | null; week52_low: number | null; current_price: number | null
  analyst_target: number | null; recommendation: string
  debt_to_equity: number | null; profit_margins: number | null
}
export async function getAssistantFundamentals(token: string, portfolioId = 'default'): Promise<FundamentalRow[]> {
  const res = await fetch(
    `${BASE}/api/v1/portfolio/assistant/fundamentals?portfolio_id=${encodeURIComponent(portfolioId)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) return []
  return res.json()
}

export type TimelineData = { dates: string[]; portfolio: number[]; nifty: number[] }
export async function getAssistantTimeline(token: string, portfolioId = 'default'): Promise<TimelineData> {
  const res = await fetch(
    `${BASE}/api/v1/portfolio/assistant/timeline?portfolio_id=${encodeURIComponent(portfolioId)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) return { dates: [], portfolio: [], nifty: [] }
  return res.json()
}

export type SummaryPeriod = 'day' | 'week' | 'month'

export type SummaryHoldingMove = {
  symbol: string
  name: string
  sector: string
  price_start: number
  price_now: number
  change_pct: number
  value_now: number
}

export type SummarySectorMove = { sector: string; weight_pct: number; change_pct: number }

export type PortfolioSuggestion = { severity: 'warning' | 'info' | 'positive'; text: string }

export type AssistantPeriodSummary = {
  period: SummaryPeriod
  has_data: boolean
  start_date?: string
  end_date?: string
  portfolio_value_start?: number
  portfolio_value_now?: number
  portfolio_change_pct?: number
  nifty_change_pct?: number | null
  nifty_value_start?: number | null
  nifty_value_now?: number | null
  sensex_change_pct?: number | null
  sensex_value_start?: number | null
  sensex_value_now?: number | null
  relative_pct?: number | null
  winners?: SummaryHoldingMove[]
  losers?: SummaryHoldingMove[]
  sector_moves?: SummarySectorMove[]
  suggestions?: PortfolioSuggestion[]
}

export async function getAssistantSummary(
  token: string,
  portfolioId = 'default',
  period: SummaryPeriod = 'week',
  date?: string,
): Promise<AssistantPeriodSummary> {
  const dateParam = period === 'day' && date ? `&date=${encodeURIComponent(date)}` : ''
  const res = await fetch(
    `${BASE}/api/v1/portfolio/assistant/summary?portfolio_id=${encodeURIComponent(portfolioId)}&period=${period}${dateParam}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) return { period, has_data: false }
  return res.json()
}

export type OhlcRow = {
  symbol: string
  name: string
  sector: string
  date: string
  open: number | null
  high: number | null
  low: number | null
  close: number
  change: number
  change_pct: number
  week_52_high: number | null
  week_52_low: number | null
  weekly_change: number | null
  weekly_change_pct: number | null
  monthly_change: number | null
  monthly_change_pct: number | null
  ltp: number | null
  ai_signal: string | null
  confidence_pct: number | null
}

export type PortfolioOhlc = { has_data: boolean; rows: OhlcRow[] }

export async function getAssistantOhlc(
  token: string,
  portfolioId = 'default',
): Promise<PortfolioOhlc> {
  const res = await fetch(
    `${BASE}/api/v1/portfolio/assistant/ohlc?portfolio_id=${encodeURIComponent(portfolioId)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) return { has_data: false, rows: [] }
  return res.json()
}

export type TaxRow = {
  symbol: string; qty: number; avg_price: number; current_price: number
  invested: number; pnl: number; days_held: number | null
  tax_type: 'STCG' | 'LTCG' | 'Unknown'; tax_rate: number; estimated_tax: number; buy_date: string
}
export type TaxData = {
  rows: TaxRow[]
  summary: { total_stcg: number; total_ltcg: number; stcg_tax: number; ltcg_tax: number; total_tax: number; ltcg_exemption_used: number; note: string }
}
export async function getAssistantTax(token: string, portfolioId = 'default'): Promise<TaxData> {
  const res = await fetch(
    `${BASE}/api/v1/portfolio/assistant/tax?portfolio_id=${encodeURIComponent(portfolioId)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) return { rows: [], summary: { total_stcg: 0, total_ltcg: 0, stcg_tax: 0, ltcg_tax: 0, total_tax: 0, ltcg_exemption_used: 0, note: '' } }
  return res.json()
}

export type DividendRow = {
  symbol: string; qty: number; avg_price: number
  dividends: { date: string; amount: number }[]
  annual_income_est: number; yield_on_cost: number; current_yield: number; total_received_est: number
}
export async function getAssistantDividends(token: string, portfolioId = 'default'): Promise<DividendRow[]> {
  const res = await fetch(
    `${BASE}/api/v1/portfolio/assistant/dividends?portfolio_id=${encodeURIComponent(portfolioId)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) return []
  return res.json()
}

export type CorrelationData = { symbols: string[]; matrix: number[][] }
export async function getAssistantCorrelation(token: string, portfolioId = 'default'): Promise<CorrelationData> {
  const res = await fetch(
    `${BASE}/api/v1/portfolio/assistant/correlation?portfolio_id=${encodeURIComponent(portfolioId)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) return { symbols: [], matrix: [] }
  return res.json()
}

export type SentimentHeadline = {
  title: string
  source: string
  url: string
  published_at: string
  sentiment_score: number
}

export type SentimentRow = {
  symbol: string
  news_count: number
  avg_sentiment: number
  bullish_count: number
  bearish_count: number
  neutral_count: number
  sentiment_label: string
  headlines: SentimentHeadline[]
}

export async function getAssistantSentiment(token: string, portfolioId = 'default'): Promise<SentimentRow[]> {
  const res = await fetch(
    `${BASE}/api/v1/portfolio/assistant/sentiment?portfolio_id=${encodeURIComponent(portfolioId)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) return []
  return res.json()
}

export type AISignalRow = {
  symbol: string
  avg_price: number
  qty: number
  signal: string
  confidence: number
  score: number
  entry_price: number
  stop_loss: number
  targets: number[]
  news_score: number
  social_score: number
  technical_score: number
  explanation: string
  holding_period: string
  risk_reward_ratio: number
  scanned_at: string | null
}

export async function getAssistantAISignals(token: string, portfolioId = 'default'): Promise<AISignalRow[]> {
  const res = await fetch(
    `${BASE}/api/v1/portfolio/assistant/ai-signals?portfolio_id=${encodeURIComponent(portfolioId)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) return []
  return res.json()
}

// ── Alerts ─────────────────────────────────────────────────────────────────

export type AlertRule = {
  id: string
  symbol: string
  price_target: number
  direction: 'above' | 'below'
  triggered: boolean
  triggered_at: string | null
  triggered_price: number | null
  created_at: string
}

export async function listAlerts(token: string): Promise<AlertRule[]> {
  const res = await fetch(`${BASE}/api/v1/alerts`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch alerts')
  return res.json()
}

export async function createAlert(
  token: string,
  symbol: string,
  price_target: number,
  direction: 'above' | 'below',
): Promise<AlertRule> {
  const res = await fetch(`${BASE}/api/v1/alerts`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ symbol, price_target, direction }),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to create alert')
  }
  return res.json()
}

export async function deleteAlert(token: string, id: string): Promise<void> {
  await fetch(`${BASE}/api/v1/alerts/${id}`, { method: 'DELETE', headers: authHeaders(token) })
}

export async function checkAlerts(token: string): Promise<AlertRule[]> {
  const res = await fetch(`${BASE}/api/v1/alerts/check`, {
    method: 'POST',
    headers: authHeaders(token),
  })
  if (!res.ok) return []
  return res.json()
}

export type PositionAlert = {
  id: string
  trade_id: string
  symbol: string
  signal: 'BUY' | 'SELL'
  event: 'stop_hit' | 'target_hit'
  entry_price: number
  stop_loss: number
  target: number
  trigger_price: number
  quantity: number
  pnl_estimate: number
  triggered_at: string
  acknowledged: boolean
}

export async function listPositionAlerts(token: string): Promise<PositionAlert[]> {
  const res = await fetch(`${BASE}/api/v1/alerts/positions`, { headers: authHeaders(token) })
  if (!res.ok) return []
  return res.json()
}

export async function ackPositionAlert(token: string, id: string): Promise<void> {
  await fetch(`${BASE}/api/v1/alerts/positions/${id}/ack`, {
    method: 'POST',
    headers: authHeaders(token),
  })
}

export async function clearPositionAlert(token: string, id: string): Promise<void> {
  await fetch(`${BASE}/api/v1/alerts/positions/${id}`, {
    method: 'DELETE',
    headers: authHeaders(token),
  })
}

// ── Trade Journal ──────────────────────────────────────────────────────────

export type JournalEntry = {
  trade_id: string
  notes: string
  rating: number
  tags: string[]
  created_at: string
  updated_at: string
}

export async function getJournalEntry(token: string, tradeId: string): Promise<JournalEntry | null> {
  const res = await fetch(`${BASE}/api/v1/journal/${tradeId}`, { headers: authHeaders(token) })
  if (res.status === 404) return null
  if (!res.ok) throw new Error('Failed to fetch journal entry')
  return res.json()
}

export async function saveJournalEntry(
  token: string,
  tradeId: string,
  notes: string,
  rating: number,
  tags: string[],
): Promise<JournalEntry> {
  const res = await fetch(`${BASE}/api/v1/journal/${tradeId}`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ notes, rating, tags }),
  })
  if (!res.ok) throw new Error('Failed to save journal entry')
  return res.json()
}

// ── Chartink ───────────────────────────────────────────────────────────────

export type ChartinkCandidate = {
  id: string
  scan_name: string
  symbol: string
  trigger_price: number
  signal: 'BUY' | 'SELL' | 'HOLD'
  confidence: number
  entry_price: number
  stop_loss: number
  target: number
  risk_reward_ratio: number
  holding_period: string
  explanation: string
  rsi: number
  adx: number
  volume_ratio: number
  batch_id: string | null
  received_at: string
}

export async function getChartinkCandidates(
  token: string,
  scanName?: string,
  limit = 50,
): Promise<ChartinkCandidate[]> {
  const params = new URLSearchParams({ limit: String(limit) })
  if (scanName) params.set('scan_name', scanName)
  const res = await fetch(`${BASE}/api/v1/chartink/candidates?${params}`, {
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error('Failed to fetch Chartink candidates')
  return res.json()
}

export async function getChartinkToday(token: string): Promise<ChartinkCandidate[]> {
  const res = await fetch(`${BASE}/api/v1/chartink/today`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch today\'s Chartink candidates')
  return res.json()
}

export type ChartinkScoringConfig = {
  rsi_healthy_min: number
  rsi_healthy_max: number
  rsi_healthy_score: number
  rsi_moderate_score: number
  rsi_extended_score: number
  adx_strong_threshold: number
  adx_strong_score: number
  adx_rising_threshold: number
  adx_rising_score: number
  adx_weak_score: number
  vol_strong_threshold: number
  vol_strong_score: number
  vol_moderate_threshold: number
  vol_moderate_score: number
  vol_mild_threshold: number
  vol_mild_score: number
  vol_weak_score: number
  macd_bullish_score: number
  trend_score: number
  atr_min_pct: number
  atr_max_pct: number
  atr_target_multiplier: number
}

export async function getChartinkScoringConfig(token: string): Promise<ChartinkScoringConfig> {
  const res = await fetch(`${BASE}/api/v1/chartink/config`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch Chartink scoring config')
  return res.json()
}

export async function updateChartinkScoringConfig(
  token: string,
  patch: Partial<ChartinkScoringConfig>,
): Promise<ChartinkScoringConfig> {
  const res = await fetch(`${BASE}/api/v1/chartink/config`, {
    method: 'PATCH',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to update Chartink scoring config')
  }
  return res.json()
}

export type ChartinkScorePreview = {
  symbol: string
  signal: 'BUY'
  confidence: number
  entry_price: number
  stop_loss: number
  target: number
  risk_reward_ratio: number
  explanation: string
  rsi: number
  adx: number
  volume_ratio: number
}

export async function previewChartinkScoringConfig(
  token: string,
  symbol: string,
  config: ChartinkScoringConfig,
): Promise<ChartinkScorePreview> {
  const res = await fetch(`${BASE}/api/v1/chartink/config/preview`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ symbol, ...config }),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to preview score')
  }
  return res.json()
}

// ── Chartink scan-link poller ("pull" half, alongside the webhook) ─────────

export type ChartinkScanLink = {
  id: string
  scan_name: string
  url: string
  poll_interval_minutes: number
  enabled: boolean
  scan_clause: string | null
  last_polled_at: string | null
  last_poll_status: string | null
  last_poll_count: number
  created_at: string
}

export async function listChartinkScanLinks(token: string): Promise<ChartinkScanLink[]> {
  const res = await fetch(`${BASE}/api/v1/chartink/scan-links`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch scan links')
  return res.json()
}

export async function createChartinkScanLink(token: string, body: {
  scan_name: string; url: string; poll_interval_minutes?: number; scan_clause?: string
}): Promise<ChartinkScanLink> {
  const res = await fetch(`${BASE}/api/v1/chartink/scan-links`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to create scan link')
  }
  return res.json()
}

export async function updateChartinkScanLink(
  token: string,
  id: string,
  patch: Partial<Pick<ChartinkScanLink, 'scan_name' | 'url' | 'poll_interval_minutes' | 'enabled' | 'scan_clause'>>,
): Promise<ChartinkScanLink> {
  const res = await fetch(`${BASE}/api/v1/chartink/scan-links/${id}`, {
    method: 'PATCH',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to update scan link')
  }
  return res.json()
}

export async function deleteChartinkScanLink(token: string, id: string): Promise<void> {
  const res = await fetch(`${BASE}/api/v1/chartink/scan-links/${id}`, {
    method: 'DELETE',
    headers: authHeaders(token),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to delete scan link')
  }
}

export type ChartinkPollResult = {
  scan_name: string
  ok: boolean
  scored: number
  error?: string
}

export async function pollChartinkScanLinkNow(token: string, id: string): Promise<ChartinkPollResult> {
  const res = await fetch(`${BASE}/api/v1/chartink/scan-links/${id}/poll-now`, {
    method: 'POST',
    headers: authHeaders(token),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to poll scan link')
  }
  return res.json()
}

export type ChartinkPollRun = {
  id: string
  scan_name: string
  status: string
  count: number
  polled_at: string
}

export async function listChartinkScanLinkRuns(token: string, id: string, limit = 20): Promise<ChartinkPollRun[]> {
  const res = await fetch(`${BASE}/api/v1/chartink/scan-links/${id}/runs?limit=${limit}`, {
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error('Failed to fetch run history')
  return res.json()
}

export type ChartinkCompareResult = {
  scan_name: string
  latest_received_at: string | null
  previous_received_at: string | null
  new: ChartinkCandidate[]
  persistent: ChartinkCandidate[]
  dropped: ChartinkCandidate[]
}

export async function compareChartinkBatches(token: string, scanName: string): Promise<ChartinkCompareResult> {
  const res = await fetch(
    `${BASE}/api/v1/chartink/compare?scan_name=${encodeURIComponent(scanName)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) throw new Error('Failed to compare scan batches')
  return res.json()
}

// ── Chartink breakout watchlist (3-in-a-row alerts) ─────────────────────────

export type ChartinkBreakoutRow = {
  id: string
  scan_name: string
  symbol: string
  appeared_date: string
  streak_count: number
  ltp: number | null
  change: number | null
  change_pct: number | null
  day_pnl_pct: number | null
  week_pnl_pct: number | null
  month_pnl_pct: number | null
  created_at: string
  // AI analysis at breakout time -- null if the scorer failed for this symbol.
  confidence: number | null
  entry_price: number | null
  stop_loss: number | null
  target: number | null
  risk_reward_ratio: number | null
  rsi: number | null
  adx: number | null
  volume_ratio: number | null
  volume: number | null
  market_cap: number | null
  beta: number | null
  explanation: string | null
  // Resolution against entry_price/stop_loss/target.
  status: 'OPEN' | 'WIN' | 'LOSS' | 'EXPIRED'
  exit_price: number | null
  closed_at: string | null
}

export async function getChartinkBreakouts(token: string, limit = 100): Promise<ChartinkBreakoutRow[]> {
  const res = await fetch(
    `${BASE}/api/v1/chartink/breakouts?limit=${limit}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) throw new Error('Failed to fetch breakout watchlist')
  return res.json()
}

// ── Legacy ──────────────────────────────────────────────────────────────────

export async function seedDefaultWatchlist(token: string): Promise<{ added: number }> {
  const res = await fetch(`${BASE}/api/v1/scanner/watchlist/seed-defaults`, {
    method: 'POST',
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error('Failed to seed defaults')
  return res.json()
}

export async function getWatchlist(token: string): Promise<WatchlistItem[]> {
  const res = await fetch(`${BASE}/api/v1/scanner/watchlist`, {
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error('Failed to fetch watchlist')
  return res.json()
}

export async function addToWatchlist(token: string, symbol: string): Promise<WatchlistItem> {
  const res = await fetch(`${BASE}/api/v1/scanner/watchlist`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ symbol }),
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error((body as { detail?: string }).detail ?? 'Failed to add symbol')
  }
  return res.json()
}

export async function removeFromWatchlist(token: string, symbol: string): Promise<void> {
  const res = await fetch(`${BASE}/api/v1/scanner/watchlist/${encodeURIComponent(symbol)}`, {
    method: 'DELETE',
    headers: authHeaders(token),
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error((body as { detail?: string }).detail ?? 'Failed to remove symbol')
  }
}

export type HistoryBar = {
  time: number   // Unix timestamp (seconds)
  open: number
  high: number
  low: number
  close: number
  volume: number
}

export type ChartPeriod = '1m' | '1D' | '5m' | '5D' | '15m' | '30m' | '45m' | '1W' | '1h' | '2h' | '1M' | '3M' | '6M' | '1Y' | '4h' | '8h'

export async function getHistory(
  token: string,
  symbol: string,
  period: ChartPeriod = '1M',
): Promise<HistoryBar[]> {
  const res = await fetch(
    `${BASE}/api/v1/scanner/history/${encodeURIComponent(symbol)}?period=${period}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch history')
  }
  return res.json()
}

export async function getQuote(token: string, symbol: string): Promise<Quote> {
  const res = await fetch(`${BASE}/api/v1/scanner/quotes/${encodeURIComponent(symbol)}`, {
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error(`Failed to fetch quote for ${symbol}`)
  return res.json()
}

export async function register(
  email: string,
  password: string,
  fullName: string,
): Promise<{ id: string; email: string }> {
  const res = await fetch(`${BASE}/api/v1/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password, full_name: fullName }),
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error((body as { detail?: string }).detail ?? 'Registration failed')
  }
  return res.json()
}

export async function forgotPassword(email: string): Promise<{ message: string; reset_token?: string }> {
  const res = await fetch(`${BASE}/api/v1/auth/forgot-password`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email }),
  })
  if (!res.ok) throw new Error('Request failed')
  return res.json()
}

export async function resetPassword(token: string, newPassword: string): Promise<void> {
  const res = await fetch(`${BASE}/api/v1/auth/reset-password`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token, new_password: newPassword }),
  })
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error((body as { detail?: string }).detail ?? 'Reset failed')
  }
}

export async function analyzeSymbol(token: string, symbol: string): Promise<AIRecommendation> {
  const res = await fetch(`${BASE}/api/v1/ai/analyze/${encodeURIComponent(symbol)}`, {
    method: 'POST',
    headers: authHeaders(token),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'AI analysis failed')
  }
  return res.json()
}

export async function analyzeBatch(token: string, symbols: string[]): Promise<AIRecommendation[]> {
  const res = await fetch(`${BASE}/api/v1/ai/analyze/batch`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ symbols }),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Batch analysis failed')
  }
  return res.json()
}

export async function validateTrade(
  token: string,
  params: { signal: string; entry_price: number; stop_loss: number; target: number; quantity: number },
): Promise<RiskCheckResult> {
  const res = await fetch(`${BASE}/api/v1/risk/validate`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  })
  if (!res.ok) throw new Error('Validation request failed')
  return res.json()
}

export async function getRiskConfig(token: string): Promise<RiskConfig> {
  const res = await fetch(`${BASE}/api/v1/risk/config`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch risk config')
  return res.json()
}

export async function getRiskStatus(token: string): Promise<RiskStatus> {
  const res = await fetch(`${BASE}/api/v1/risk/status`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch risk status')
  return res.json()
}

export async function runBacktest(
  token: string,
  symbol: string,
  period: string,
  strategy: string,
): Promise<BacktestResult> {
  const res = await fetch(`${BASE}/api/v1/backtest/run`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ symbol, period, strategy }),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Backtest failed')
  }
  return res.json()
}

export async function listTrades(token: string, status?: string): Promise<Trade[]> {
  const url = status
    ? `${BASE}/api/v1/paper/trades?status=${encodeURIComponent(status)}`
    : `${BASE}/api/v1/paper/trades`
  const res = await fetch(url, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch trades')
  return res.json()
}

export async function placeTrade(token: string, body: PlaceTradeBody): Promise<Trade> {
  const res = await fetch(`${BASE}/api/v1/paper/trades`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error((data as { detail?: string }).detail ?? 'Failed to place trade')
  }
  return res.json()
}

// ── MCX Natural Gas ──────────────────────────────────────────────────────────

export type NgQuote = {
  tradingsymbol: string
  name: string
  expiry: string
  lot_size: number
  tick_size: number
  last_price: number
  open: number
  high: number
  low: number
  prev_close: number
  change: number
  change_pct: number
  volume: number
  oi: number
  oi_day_high: number
  oi_day_low: number
  // True when Zerodha was unreachable (missing session or expired daily
  // token) and this is the last successfully fetched quote instead of a
  // live one -- see mcx_service.py's get_quote() fallback. as_of is when
  // that quote was actually fetched.
  stale?: boolean
  as_of?: string
}

export type McxTrade = Trade & { lots: number }
export type McxContract =
  | 'NG' | 'NGMINI'
  | 'NG_JAN' | 'NG_FEB' | 'NG_MAR' | 'NG_APR' | 'NG_MAY' | 'NG_JUN'
  | 'NG_JUL' | 'NG_AUG' | 'NG_SEP' | 'NG_OCT' | 'NG_NOV' | 'NG_DEC'

export type PlaceNgTradeBody = {
  signal: 'BUY' | 'SELL'
  lots: number
  stop_loss: number
  target: number
  limit_price?: number
  contract?: McxContract
}

export async function getNgQuote(token: string, contract: McxContract = 'NG'): Promise<NgQuote> {
  const res = await fetch(`${BASE}/api/v1/mcx/ng/quote?contract=${contract}`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MCX quote')
  }
  return res.json()
}

export async function listNgTrades(token: string, status?: string): Promise<McxTrade[]> {
  const url = status
    ? `${BASE}/api/v1/mcx/ng/trades?trade_status=${encodeURIComponent(status)}`
    : `${BASE}/api/v1/mcx/ng/trades`
  const res = await fetch(url, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch MCX trades')
  return res.json()
}

export async function placeNgTrade(token: string, body: PlaceNgTradeBody): Promise<McxTrade> {
  const res = await fetch(`${BASE}/api/v1/mcx/ng/trades`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error((data as { detail?: string }).detail ?? 'Failed to place MCX trade')
  }
  return res.json()
}

export async function closeNgTrade(token: string, tradeId: string, exitPrice?: number): Promise<McxTrade> {
  const url = exitPrice != null
    ? `${BASE}/api/v1/mcx/ng/trades/${tradeId}/close?exit_price=${exitPrice}`
    : `${BASE}/api/v1/mcx/ng/trades/${tradeId}/close`
  const res = await fetch(url, { method: 'POST', headers: authHeaders(token) })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error((data as { detail?: string }).detail ?? 'Failed to close MCX trade')
  }
  return res.json()
}

export async function cancelNgTrade(token: string, tradeId: string): Promise<McxTrade> {
  const res = await fetch(`${BASE}/api/v1/mcx/ng/trades/${tradeId}/cancel`, {
    method: 'POST',
    headers: authHeaders(token),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error((data as { detail?: string }).detail ?? 'Failed to cancel MCX trade')
  }
  return res.json()
}

export async function getNgHistory(
  token: string,
  period: ChartPeriod = '1D',
  contract: McxContract = 'NG',
): Promise<HistoryBar[]> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/ng/history?period=${period}&contract=${contract}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MCX history')
  }
  return res.json()
}

export type NgRangeStats = {
  contract: string
  day_high: number
  day_low: number
  week_high: number
  week_low: number
  month_high: number
  month_low: number
  // Classic floor-trader pivots off the last completed daily candle --
  // absent on the first trading day of a newly-listed contract (no prior
  // candle to derive them from yet).
  pivot?: number
  r1?: number
  s1?: number
  r2?: number
  s2?: number
  r3?: number
  s3?: number
}

export async function getNgRangeStats(token: string, contract: McxContract = 'NG'): Promise<NgRangeStats> {
  const res = await fetch(`${BASE}/api/v1/mcx/ng/range-stats?contract=${contract}`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MCX range stats')
  }
  return res.json()
}

export type NgDashboardSnapshot = {
  date: string
  tradingsymbol: string
  last_price: number
  open: number
  high: number
  low: number
  prev_close: number
  change: number
  change_pct: number
  volume: number
  oi: number
  oi_day_high: number
  oi_day_low: number
  buy_score_pct: number
  buy_verdict: string
  sell_score_pct: number
  sell_verdict: string
}

export async function getNgDashboardHistory(
  token: string,
  contract: McxContract = 'NG',
  days = 90,
): Promise<NgDashboardSnapshot[]> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/ng/dashboard-history?contract=${contract}&days=${days}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MCX dashboard history')
  }
  return res.json()
}

// One row's daily snapshot from the Global Natural Gas Symbols table --
// `key` is the stable row identifier ("NG" | "NGMINI" | "henry_hub" | "ttf"),
// not each row's own tradingsymbol/ticker (MCX's changes monthly on roll).
export type NgGlobalSymbolSnapshot = {
  key: string
  date: string
  display_symbol: string
  ltp: number | null
  change_pct: number | null
  high: number | null
  low: number | null
  trend: string
  ai_strength: number | null
}

export async function getNgGlobalSymbolsHistory(
  token: string,
  days = 90,
): Promise<NgGlobalSymbolSnapshot[]> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/ng/global-symbols-history?days=${days}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch Global Symbols history')
  }
  return res.json()
}

export async function getNgGlobalHistory(token: string): Promise<HistoryBar[]> {
  const res = await fetch(`${BASE}/api/v1/mcx/ng/global-history`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch global NG history')
  }
  return res.json()
}

export type NgTradeSignal = {
  direction: 'BUY' | 'SELL'
  tradingsymbol: string | null
  score_pct: number | null
  generated_at: string
  entry_price: number
  stop_loss: number
  target_1: number
  target_2: number | null
  status: 'OPEN' | 'CLOSED'
  result: 'WIN' | 'LOSS' | 'EXPIRED' | null
  exit_price: number | null
  pnl: number | null
  closed_at: string | null
  days_to_close: number | null
}
export type NgSignalAccuracy = { resolved: number; wins: number; accuracy_pct: number | null }
export type NgSignalsResponse = { contract: string; signals: NgTradeSignal[]; accuracy: NgSignalAccuracy }

export async function getNgSignals(
  token: string,
  contract: McxContract = 'NG',
  limit = 50,
): Promise<NgSignalsResponse> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/ng/signals?contract=${contract}&limit=${limit}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MCX trade signals')
  }
  return res.json()
}

export type McxBacktestStats = {
  total_signals: number
  resolved: number
  wins: number
  losses: number
  expired: number
  win_rate_pct: number | null
  total_pnl: number | null
  avg_pnl: number | null
  profit_factor: number | null
  avg_days_to_close: number | null
}
export type McxBacktestWindow = {
  window_days: number
  since: string
  overall: McxBacktestStats
  ng: McxBacktestStats
  metals: McxBacktestStats
}
export type McxBacktestReport = Record<string, McxBacktestWindow>

export async function getMcxBacktest(token: string): Promise<McxBacktestReport> {
  const res = await fetch(`${BASE}/api/v1/mcx/backtest`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MCX backtest report')
  }
  return res.json()
}

export type McxDashboardRow = {
  contract: string
  name: string
  icon: string
  market: 'ng' | 'metals'
  tradingsymbol: string | null
  ltp: number | null
  change_pct: number | null
  ai_score_pct: number
  direction: 'BUY' | 'SELL'
  verdict: 'TRADE' | 'WATCHLIST' | 'NO_TRADE'
  score_updated_at: string
  predicted: {
    '1m': number | null; '5m': number | null; '15m': number | null; '30m': number | null
    '1h': number | null; '4h': number | null; '6h': number | null; '8h': number | null
  }
}
export type McxRankedDashboard = {
  generated_at: string
  ranked: McxDashboardRow[]
  total_tracked: number
  total_contracts: number
}

export async function getMyTradingDashboard(token: string, limit = 10): Promise<McxRankedDashboard> {
  const res = await fetch(`${BASE}/api/v1/mcx/my-dashboard?limit=${limit}`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch My Trading Dashboard')
  }
  return res.json()
}

// Every AI-generated trade signal (mcx_trade_signals -- same collection the
// per-contract MCX page's "Trade Signals" tab reads) across every tracked
// contract, each compared against its current LTP and the underlying
// contract's own 1d/1w/1m price change -- see
// mcx_my_dashboard_service.py:get_all_signals (backend). Superset of
// NgTradeSignal's fields, so the two intentionally stay in sync.
export type McxAllSignalRow = {
  contract: string
  name: string
  icon: string
  market: 'ng' | 'metals'
  tradingsymbol: string | null
  direction: 'BUY' | 'SELL'
  score_pct: number | null
  generated_at: string
  entry_price: number
  stop_loss: number
  target_1: number
  target_2: number | null
  status: 'OPEN' | 'CLOSED'
  result: 'WIN' | 'LOSS' | 'EXPIRED' | null
  exit_price: number | null
  pnl: number | null
  closed_at: string | null
  days_to_close: number | null
  ltp: number | null
  change_vs_entry_pct: number | null
  change_1d_pct: number | null
  change_1w_pct: number | null
  change_1m_pct: number | null
}
export type McxAllSignalsResponse = { generated_at: string; signals: McxAllSignalRow[] }

export async function getAllMcxSignals(token: string, limit = 200): Promise<McxAllSignalsResponse> {
  const res = await fetch(`${BASE}/api/v1/mcx/my-dashboard/signals?limit=${limit}`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MCX trade signals')
  }
  return res.json()
}

// Crisp end-of-day-style trading summary for one MCX contract -- see
// mcx_day_summary_service.py (backend). `market` picks NG's vs Metals'
// identical-shape route, so this one type/pair of functions covers every
// contract on My Trading Dashboard (McxDashboardRow.market already tells the
// caller which to use).
export type McxDaySummary = {
  contract: string
  tradingsymbol: string
  date: string
  close: number
  open: number
  high: number
  low: number
  prev_close: number
  change: number
  change_pct: number
  volume: number
  oi: number
  day_high: number
  day_low: number
  week_high: number
  week_low: number
  month_high: number
  month_low: number
  trend_direction: string | null
  trend_strength: number | null
  ai_lean: 'BUY' | 'SELL'
  ai_score_pct: number
  ai_verdict: string
  gap_pct: number
  new_extremes: string[]
  narrative: string
}

function mcxDaySummaryBasePath(market: 'ng' | 'metals'): string {
  return market === 'metals' ? '/api/v1/mcx/metals' : '/api/v1/mcx/ng'
}

export async function getMcxDaySummary(
  token: string,
  contract: string,
  market: 'ng' | 'metals',
): Promise<McxDaySummary> {
  const res = await fetch(
    `${BASE}${mcxDaySummaryBasePath(market)}/day-summary?contract=${contract}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch day summary')
  }
  return res.json()
}

export async function getMcxDaySummaryHistory(
  token: string,
  contract: string,
  market: 'ng' | 'metals',
  days = 30,
): Promise<McxDaySummary[]> {
  const res = await fetch(
    `${BASE}${mcxDaySummaryBasePath(market)}/day-summary-history?contract=${contract}&days=${days}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch day summary history')
  }
  return res.json()
}

// ── Crypto ────────────────────────────────────────────────────────────────────

export type CryptoCoin = 'BTC' | 'ETH' | 'BNB' | 'SOL' | 'XRP' | 'ADA' | 'DOGE'

export type CryptoQuote = {
  code: CryptoCoin
  name: string
  image: string | null
  price: number
  price_usd: number | null
  change_24h: number | null
  change_pct_24h: number | null
  high_24h: number | null
  low_24h: number | null
  market_cap: number | null
  market_cap_rank: number | null
  volume_24h: number | null
  last_updated: string | null
}

export type CryptoHistoryPoint = { time: number; price: number }
export type CryptoOhlcPeriod = '1m' | '5m' | '15m' | '30m' | '1h' | '4h' | '8h' | '1D' | '1W' | '1M'

export type CryptoPredictedPoint = { time: number; predicted_close: number; upper: number; lower: number }
export type CryptoPrediction = {
  coin: CryptoCoin
  period: CryptoOhlcPeriod
  last_actual_time?: number
  last_actual_close?: number
  predicted: CryptoPredictedPoint[]
  method: string
  note?: string
}

// The Ranked Crypto Prediction table's 3 columns -- a deliberately
// narrower set than the full CryptoOhlcPeriod the chart's selector
// offers, matching backend crypto_prediction_service.RANKED_PERIODS.
export type CryptoRankedPeriod = '15m' | '1h' | '1D'

export type CryptoRankedRow = {
  code: CryptoCoin
  name: string
  price: number | null
  price_usd: number | null
  change_pct_24h: number | null
  predicted: Record<CryptoRankedPeriod, number | null>
}
export type CryptoRankedResponse = { generated_at: string; ranked: CryptoRankedRow[] }

export async function getCryptoQuotes(token: string): Promise<CryptoQuote[]> {
  const res = await fetch(`${BASE}/api/v1/crypto/quotes`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch crypto quotes')
  }
  return res.json()
}

export async function getCryptoHistory(
  token: string, coin: CryptoCoin, days: string = '1',
): Promise<CryptoHistoryPoint[]> {
  const res = await fetch(
    `${BASE}/api/v1/crypto/history?coin=${coin}&days=${days}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch crypto history')
  }
  return res.json()
}

export async function getCryptoOhlc(
  token: string, coin: CryptoCoin, period: CryptoOhlcPeriod = '30m',
): Promise<HistoryBar[]> {
  const res = await fetch(
    `${BASE}/api/v1/crypto/ohlc?coin=${coin}&period=${period}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch crypto OHLC')
  }
  const bars: Omit<HistoryBar, 'volume'>[] = await res.json()
  return bars.map(b => ({ ...b, volume: 0 }))
}

export async function getCryptoPredict(
  token: string, coin: CryptoCoin, period: CryptoOhlcPeriod = '30m',
): Promise<CryptoPrediction> {
  const res = await fetch(
    `${BASE}/api/v1/crypto/predict?coin=${coin}&period=${period}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch crypto prediction')
  }
  return res.json()
}

export async function getCryptoRanked(token: string): Promise<CryptoRankedResponse> {
  const res = await fetch(`${BASE}/api/v1/crypto/ranked`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch ranked crypto predictions')
  }
  return res.json()
}

// ── USA Stocks ────────────────────────────────────────────────────────────────

// Not a fixed Literal union -- the tracked list is the base 50 plus
// whatever's been added via POST /usa-stocks/custom (shared across all
// users), so any string ticker can come back from the API.
export type UsaStockCode = string

export type UsaStockQuote = {
  code: UsaStockCode
  price: number
  change: number
  change_pct: number
  day_high: number
  day_low: number
  prev_close: number
  volume: number
  is_custom: boolean
}

// yfinance offers no native 4h/8h (unlike Binance for crypto) -- see
// usa_stocks_service.PERIODS.
export type UsaStockOhlcPeriod = '1m' | '5m' | '15m' | '30m' | '1h' | '1D' | '1W' | '1M'

export type UsaStockPredictedPoint = { time: number; predicted_close: number; upper: number; lower: number }
export type UsaStockPrediction = {
  code: UsaStockCode
  period: UsaStockOhlcPeriod
  last_actual_time?: number
  last_actual_close?: number
  predicted: UsaStockPredictedPoint[]
  method: string
  note?: string
}

// Matches backend usa_stocks_prediction_service.RANKED_PERIODS.
export type UsaStockRankedPeriod = '15m' | '1h' | '1D'

export type UsaStockRankedRow = {
  code: UsaStockCode
  price: number | null
  change_pct: number | null
  predicted: Record<UsaStockRankedPeriod, number | null>
}
export type UsaStockRankedResponse = { generated_at: string; ranked: UsaStockRankedRow[] }

// Matches backend usa_stocks_prediction_service.get_top_picks.
export type UsaStockSignal = 'BUY' | 'SELL' | 'HOLD'
export type UsaStockTopPick = {
  code: UsaStockCode
  price: number
  change_pct: number | null
  signal: UsaStockSignal
  ai_score: number
  day: { predicted_close: number; change_pct: number }
  week: { predicted_close: number | null; change_pct: number | null }
}
export type UsaStockTopPicksResponse = { generated_at: string; method: string; picks: UsaStockTopPick[] }

// Matches backend usa_stocks_movers_service.get_movers.
export type UsaMoverPeriod = 'day' | 'week' | 'month'
export type UsaStockMoverEntry = {
  code: UsaStockCode
  price: number
  change_pct: number | null
  volume: number
}
export type UsaStockMomentumEntry = {
  code: UsaStockCode
  price: number
  rsi: number
  bias: 'Bullish' | 'Bearish'
}
export type UsaStockMoversPeriodBlock = {
  gainers: UsaStockMoverEntry[]
  losers: UsaStockMoverEntry[]
  most_active: UsaStockMoverEntry[]
}
export type UsaStockMoversResponse = {
  generated_at: string
  method: string
  day: UsaStockMoversPeriodBlock
  week: UsaStockMoversPeriodBlock
  month: UsaStockMoversPeriodBlock
  momentum: UsaStockMomentumEntry[]
}

export async function getUsaStockQuotes(token: string): Promise<UsaStockQuote[]> {
  const res = await fetch(`${BASE}/api/v1/usa-stocks/quotes`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch USA stock quotes')
  }
  return res.json()
}

export async function getUsaStockOhlc(
  token: string, code: UsaStockCode, period: UsaStockOhlcPeriod = '30m',
): Promise<HistoryBar[]> {
  const res = await fetch(
    `${BASE}/api/v1/usa-stocks/ohlc?code=${code}&period=${period}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch USA stock OHLC')
  }
  const bars: Omit<HistoryBar, 'volume'>[] = await res.json()
  return bars.map(b => ({ ...b, volume: 0 }))
}

export async function getUsaStockPredict(
  token: string, code: UsaStockCode, period: UsaStockOhlcPeriod = '30m',
): Promise<UsaStockPrediction> {
  const res = await fetch(
    `${BASE}/api/v1/usa-stocks/predict?code=${code}&period=${period}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch USA stock prediction')
  }
  return res.json()
}

export async function getUsaStockRanked(token: string): Promise<UsaStockRankedResponse> {
  const res = await fetch(`${BASE}/api/v1/usa-stocks/ranked`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch ranked USA stock predictions')
  }
  return res.json()
}

export async function getUsaStockTopPicks(token: string, limit = 5): Promise<UsaStockTopPicksResponse> {
  const res = await fetch(`${BASE}/api/v1/usa-stocks/top-picks?limit=${limit}`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch USA stock top picks')
  }
  return res.json()
}

export async function getUsaStockMovers(token: string, limit = 5): Promise<UsaStockMoversResponse> {
  const res = await fetch(`${BASE}/api/v1/usa-stocks/movers?limit=${limit}`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch USA stock movers')
  }
  return res.json()
}

export async function addUsaStock(token: string, code: string): Promise<UsaStockQuote> {
  const res = await fetch(`${BASE}/api/v1/usa-stocks/custom`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ code }),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to add stock')
  }
  return res.json()
}

export async function removeUsaStock(token: string, code: string): Promise<void> {
  const res = await fetch(`${BASE}/api/v1/usa-stocks/custom/${encodeURIComponent(code)}`, {
    method: 'DELETE',
    headers: authHeaders(token),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to remove stock')
  }
}

// ── International Market (global indices) ───────────────────────────────────

export type InternationalMarketTrend = 'Bullish' | 'Bearish' | 'Neutral'
export type InternationalMarketSignal = 'BUY' | 'HOLD' | 'SELL'

export type InternationalMarketRow = {
  code: string
  name: string
  region: string
  group: string
  price: number | null
  change: number | null
  change_pct: number | null
  open: number | null
  day_high: number | null
  day_low: number | null
  prev_close: number | null
  year_high: number | null
  year_low: number | null
  volume: number | null
  market_cap: number | null
  gap: number | null
  gap_pct: number | null
  market_status: string | null
  trend: InternationalMarketTrend
  signal: InternationalMarketSignal
  ai_score: number
  confidence_pct: number
}

export type InternationalMarketDashboard = {
  generated_at: string
  period: string
  method: string
  ranked: InternationalMarketRow[]
}

export async function getInternationalMarketDashboard(token: string): Promise<InternationalMarketDashboard> {
  const res = await fetch(`${BASE}/api/v1/international-market/dashboard`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch International Market dashboard')
  }
  return res.json()
}

// The 9 timeframes AI Prediction covers -- 4h/8h have no native yfinance
// interval, extrapolated from 1h candles instead (see
// global_indices_prediction_service.py).
export type InternationalMarketPredictionPeriod = '5m' | '15m' | '30m' | '1h' | '4h' | '8h' | '1D' | '1W' | '1M'

export type InternationalMarketPredictedPoint = {
  predicted_close: number
  upper: number
  lower: number
  pct_change: number
}

export type InternationalMarketPrediction = {
  code: string
  generated_at: string
  method: string
  predicted: Record<InternationalMarketPredictionPeriod, InternationalMarketPredictedPoint | null>
}

export async function getInternationalMarketPrediction(token: string, code: string): Promise<InternationalMarketPrediction> {
  const res = await fetch(
    `${BASE}/api/v1/international-market/predict?code=${encodeURIComponent(code)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch International Market prediction')
  }
  return res.json()
}

export type NgGlobalSymbolRow = {
  symbol: string
  display_symbol: string
  exchange: string
  market: string
  ltp: number | null
  change: number | null
  change_pct: number | null
  open: number | null
  high: number | null
  low: number | null
  prev_close: number | null
  trend: 'BULLISH' | 'BEARISH' | 'NEUTRAL' | 'UNKNOWN'
  ai_strength: number | null
  ai_strength_source: 'ai-score' | 'trend-strength' | null
  next_event: string | null
  next_event_label: string | null
  note?: string
}

export async function getNgGlobalSymbols(token: string): Promise<NgGlobalSymbolRow[]> {
  const res = await fetch(`${BASE}/api/v1/mcx/ng/global-symbols`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch global Natural Gas symbols')
  }
  return res.json()
}

export type NgNewsArticle = {
  title: string
  source: string
  url: string
  published_at: string
  sentiment_score: number
  summary: string
}
export type NgNewsResponse = { articles: NgNewsArticle[]; avg_sentiment: number | null }

export async function getNgNews(token: string, limit = 20): Promise<NgNewsResponse> {
  const res = await fetch(`${BASE}/api/v1/mcx/ng/news?limit=${limit}`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch NG news')
  }
  return res.json()
}

export type NgPredictedPoint = { time: number; predicted_close: number; upper: number; lower: number }
export type NgPredictionHistoryPoint = NgPredictedPoint & { actual_close: number | null; hit: boolean | null }
export type NgPredictionAccuracy = {
  sample_size: number
  hit_rate_pct: number | null
  avg_error_pct: number | null
  // Present once this period has ever auto-recalibrated (see
  // mcx_prediction_service.py's ACCURACY_RECALIBRATE_BELOW_PCT): the stats
  // above are windowed to resolved predictions since recalibrated_at, not
  // all-time -- full prediction history (pre- and post-recalibration) still
  // shows in `history`, this only changes what the % is computed from.
  recalibrated_at?: string
  recalibrated?: boolean
  recalibrated_from_pct?: number
  // avg_error_pct at the moment recalibration triggered -- how far below
  // 100% the prediction had drifted, persisted alongside recalibrated_at so
  // it stays visible on every later call, not just the one where it fired.
  recalibrated_deviation_pct?: number
}
export type NgSessionOpenReference = { time: number; price: number }

export type NgPrediction = {
  contract: string
  period: string
  generated_at?: string
  last_actual_time?: number
  last_actual_close?: number
  predicted: NgPredictedPoint[]
  history: NgPredictionHistoryPoint[]
  accuracy: NgPredictionAccuracy
  method: string
  note?: string
  session_open_reference?: NgSessionOpenReference | null
}

// "1Wk"/"1Mo" are calendar-bucketed periods only valid for prediction calls
// (ISO week / calendar month) -- not part of ChartPeriod since the candle
// chart itself has no such display period, so this widens beyond it.
export type PredictionPeriod = ChartPeriod | '1Wk' | '1Mo'

export async function getNgPrediction(
  token: string,
  contract: McxContract = 'NG',
  period: PredictionPeriod = '15m',
): Promise<NgPrediction> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/ng/predict?period=${period}&contract=${contract}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MCX prediction')
  }
  return res.json()
}

export async function getNgGlobalPrediction(token: string): Promise<NgPrediction> {
  const res = await fetch(`${BASE}/api/v1/mcx/ng/global-prediction`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch global NG prediction')
  }
  return res.json()
}

export type NgPredictionArchive = {
  contract: string
  period: string
  date: string
  history: NgPredictionHistoryPoint[]
}

export async function getNgPredictionArchive(
  token: string,
  contract: McxContract,
  period: PredictionPeriod,
  date: string,
): Promise<NgPredictionArchive> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/ng/predict-archive?period=${period}&contract=${contract}&date=${date}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MCX prediction archive')
  }
  return res.json()
}

export type TrendState = 'STABLE' | 'WEAKENING' | 'JUST_CHANGED'
export type TrendTimeframe = {
  direction: 'BULLISH' | 'BEARISH' | 'NEUTRAL' | 'UNKNOWN'
  strength: number
  reason?: string
  change_state?: TrendState
  adx?: number | null
}
export type NgTrendLadder = {
  contract: string
  tradingsymbol: string
  computed_at: string
  ladder: Record<string, TrendTimeframe>
}

export async function getNgTrend(token: string, contract: McxContract = 'NG'): Promise<NgTrendLadder> {
  const res = await fetch(`${BASE}/api/v1/mcx/ng/trend?contract=${contract}`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MCX trend')
  }
  return res.json()
}

// One trend-change alert email actually sent (see mcx_trend_service.py's
// McxTrendHistoryRepository) -- `changes` only ever contains JUST_CHANGED
// entries, since WEAKENING triggers an in-app notification but not an email.
export type NgTrendChangeEntry = {
  contract: string
  tradingsymbol: string
  changes: {
    timeframe: string
    state: string
    direction: string
    strength: number
    previous_direction: string | null
  }[]
  subject: string
  sent_at: string
}

export async function getNgTrendHistory(
  token: string,
  contract: McxContract = 'NG',
  limit = 50,
): Promise<NgTrendChangeEntry[]> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/ng/trend-history?contract=${contract}&limit=${limit}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch trend change history')
  }
  return res.json()
}

// ── MCX NG-AI Pro v1 score ───────────────────────────────────────────────────

export type NgScoreCheck = { label: string; passed: boolean; points: number; max: number; note: string }
export type NgScoreCategory = {
  name: string
  weight: number
  earned: number
  available: number
  checks: NgScoreCheck[]
  excluded: string[]
}
export type NgAiScore = {
  contract: string
  tradingsymbol: string
  direction: 'BUY' | 'SELL'
  price: number
  score_pct: number
  verdict: 'TRADE' | 'WATCHLIST' | 'NO_TRADE'
  points_earned: number
  points_available: number
  points_nominal_total: number
  categories: NgScoreCategory[]
  entry: {
    as_of: string
    entry_price: number
    stop_loss: number
    stop_loss_distance: number
    target_1: number
    target_1_pct_of_position: number
    target_2: number
    target_2_pct_of_position: number
    trail_remainder_note: string
  }
  position_sizing: {
    capital: number
    risk_pct: number
    risk_amount: number
    lot_size: number
    one_lot_risk: number | null
    suggested_lots: number
    note: string | null
  }
  risk_rules: {
    max_trades_per_day: number
    stop_after_consecutive_losses: number
    daily_loss_limit_pct: number
    daily_profit_target_pct: string
    never_average_down: boolean
  }
  candles_used: number
  correlation_inputs: Record<string, number | null>
  // Plain-language readout of the categories above, grouped into the four
  // reason buckets, plus what invalidates the call and what the mirrored
  // opposite-direction case would look like -- see build_reasoning() in
  // mcx_ai_score_service.py (backend). No new data/LLM call: this is the
  // same category checks already in `categories`, just synthesized as text.
  reasoning: {
    technical_reason: string
    fundamental_reason: string
    sentiment_reason: string
    macro_reason: string
    alternative_scenario: string
    invalidation_level: string
  }
}

export async function getNgAiScore(
  token: string,
  direction: 'BUY' | 'SELL' = 'BUY',
  capital = 100000,
  contract: McxContract = 'NG',
): Promise<NgAiScore> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/ng/ai-score?direction=${direction}&capital=${capital}&contract=${contract}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch AI score')
  }
  return res.json()
}

// RSI-14 Reversion (20/80, SL 2.5%/TG 5.0%/trail 2.0%, 5-min candles) -- the
// AI Strategy Lab's #1 ranked, walk-forward-validated candidate specifically
// for Natural Gas Mini (see backend mcx_rsi_signal_service.py). Stateless:
// recomputed by replaying recent candle history on every call, so "is a
// position open right now" always reflects the live series, not a stored flag.
export type NgRsiSignal = {
  contract: string
  version: 'v1.0' | 'v2.0' | 'v2.1' | 'v2.2' | 'v3.0'
  strategy: string
  interval: string
  status: 'FLAT' | 'IN_POSITION'
  direction: 'LONG' | 'SHORT' | null
  rsi: number | null
  as_of: string
  position: {
    direction: 'LONG' | 'SHORT' | null
    entry_time: string | null
    entry_price: number | null
    stop_loss: number | null
    target: number | null
    trailing_stop: number | null
  } | null
  last_signal: {
    type: 'BUY' | 'SELL' | 'EXIT'
    time: string | null
    price: number | null
    exit_reason: string | null
  } | null
  // Completed entry -> exit round trips within the fetched lookback window
  // (~15 days of 5-min candles) -- not persisted, just the replay's own
  // trade log, most recent first.
  recent_trades: {
    direction: 'LONG' | 'SHORT'
    entry_time: string
    entry_price: number
    exit_time: string
    exit_price: number
    exit_reason: string
    pnl: number
    pnl_pct: number
  }[]
  // v3.0/v2.1/v2.2 filters -- true only when an RSI entry condition is met
  // right now but the Time (EIA report window), Regime (ADX trend filter),
  // or Volatility (extreme ATR) filter is holding it back.
  blocked_by_time_filter: boolean
  blocked_by_regime_filter: boolean
  blocked_by_volatility_filter: boolean
}

export async function getNgRsiSignal(
  token: string, capital = 100000, version: 'v1.0' | 'v2.0' | 'v2.1' | 'v2.2' | 'v3.0' = 'v1.0',
): Promise<NgRsiSignal> {
  const res = await fetch(`${BASE}/api/v1/mcx/ng/rsi-signal?capital=${capital}&version=${version}`, {
    headers: authHeaders(token),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch RSI signal')
  }
  return res.json()
}

// ── MCX Base & Precious Metals ────────────────────────────────────────────────
// Sibling to the NG section above -- same response shapes (reuses NgQuote,
// NgRangeStats, NgDashboardSnapshot, NgSignalsResponse, NgPrediction,
// NgPredictionArchive, NgTrendLadder, NgAiScore, McxTrade as-is), just a
// different contract union and endpoint prefix (/mcx/metals/* vs /mcx/ng/*).
// No global-symbols/news equivalents -- those are NG-specific widgets, out
// of scope for metals.

export type McxMetalsContract =
  | 'ALUMINIUM' | 'ALUMINI' | 'COPPER' | 'LEAD' | 'LEADMINI' | 'NICKEL' | 'ZINC' | 'ZINCMINI'
  | 'GOLD' | 'GOLDMINI' | 'GOLDTEN' | 'GOLDGUINEA' | 'GOLDPETAL'
  | 'SILVER' | 'SILVERMINI' | 'SILVERMICRO' | 'SILVER100'

export type PlaceMetalTradeBody = {
  signal: 'BUY' | 'SELL'
  lots: number
  stop_loss: number
  target: number
  limit_price?: number
  contract?: McxMetalsContract
}

export async function getMetalQuote(token: string, contract: McxMetalsContract = 'GOLD'): Promise<NgQuote> {
  const res = await fetch(`${BASE}/api/v1/mcx/metals/quote?contract=${contract}`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch metals quote')
  }
  return res.json()
}

export async function listMetalTrades(token: string, status?: string): Promise<McxTrade[]> {
  const url = status
    ? `${BASE}/api/v1/mcx/metals/trades?trade_status=${encodeURIComponent(status)}`
    : `${BASE}/api/v1/mcx/metals/trades`
  const res = await fetch(url, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch metals trades')
  return res.json()
}

export async function placeMetalTrade(token: string, body: PlaceMetalTradeBody): Promise<McxTrade> {
  const res = await fetch(`${BASE}/api/v1/mcx/metals/trades`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error((data as { detail?: string }).detail ?? 'Failed to place metals trade')
  }
  return res.json()
}

export async function closeMetalTrade(token: string, tradeId: string, exitPrice?: number): Promise<McxTrade> {
  const url = exitPrice != null
    ? `${BASE}/api/v1/mcx/metals/trades/${tradeId}/close?exit_price=${exitPrice}`
    : `${BASE}/api/v1/mcx/metals/trades/${tradeId}/close`
  const res = await fetch(url, { method: 'POST', headers: authHeaders(token) })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error((data as { detail?: string }).detail ?? 'Failed to close metals trade')
  }
  return res.json()
}

export async function cancelMetalTrade(token: string, tradeId: string): Promise<McxTrade> {
  const res = await fetch(`${BASE}/api/v1/mcx/metals/trades/${tradeId}/cancel`, {
    method: 'POST',
    headers: authHeaders(token),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error((data as { detail?: string }).detail ?? 'Failed to cancel metals trade')
  }
  return res.json()
}

export async function getMetalHistory(
  token: string,
  period: ChartPeriod = '1D',
  contract: McxMetalsContract = 'GOLD',
): Promise<HistoryBar[]> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/metals/history?period=${period}&contract=${contract}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch metals history')
  }
  return res.json()
}

export async function getMetalRangeStats(token: string, contract: McxMetalsContract = 'GOLD'): Promise<NgRangeStats> {
  const res = await fetch(`${BASE}/api/v1/mcx/metals/range-stats?contract=${contract}`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch metals range stats')
  }
  return res.json()
}

export async function getMetalDashboardHistory(
  token: string,
  contract: McxMetalsContract = 'GOLD',
  days = 90,
): Promise<NgDashboardSnapshot[]> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/metals/dashboard-history?contract=${contract}&days=${days}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch metals dashboard history')
  }
  return res.json()
}

export async function getMetalSignals(
  token: string,
  contract: McxMetalsContract = 'GOLD',
  limit = 50,
): Promise<NgSignalsResponse> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/metals/signals?contract=${contract}&limit=${limit}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch metals trade signals')
  }
  return res.json()
}

export async function getMetalPrediction(
  token: string,
  contract: McxMetalsContract = 'GOLD',
  period: PredictionPeriod = '15m',
): Promise<NgPrediction> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/metals/predict?period=${period}&contract=${contract}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch metals prediction')
  }
  return res.json()
}

export async function getMetalPredictionArchive(
  token: string,
  contract: McxMetalsContract,
  period: PredictionPeriod,
  date: string,
): Promise<NgPredictionArchive> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/metals/predict-archive?period=${period}&contract=${contract}&date=${date}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch metals prediction archive')
  }
  return res.json()
}

export async function getMetalTrend(token: string, contract: McxMetalsContract = 'GOLD'): Promise<NgTrendLadder> {
  const res = await fetch(`${BASE}/api/v1/mcx/metals/trend?contract=${contract}`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch metals trend')
  }
  return res.json()
}

export async function getMetalAiScore(
  token: string,
  direction: 'BUY' | 'SELL' = 'BUY',
  capital = 100000,
  contract: McxMetalsContract = 'GOLD',
): Promise<NgAiScore> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/metals/ai-score?direction=${direction}&capital=${capital}&contract=${contract}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch metals AI score')
  }
  return res.json()
}

// Reuses NgNewsResponse/NgNewsArticle -- identical response shape to NG's
// own news feed, just backed by /mcx/metals/news (a separate feed+collection).
export async function getMetalNews(token: string, limit = 20): Promise<NgNewsResponse> {
  const res = await fetch(`${BASE}/api/v1/mcx/metals/news?limit=${limit}`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch metals news')
  }
  return res.json()
}

// ── MTS Silver Strategy ──────────────────────────────────────────────────────
//
// Multi-timeframe (1H/15M/5M) scorer for MCX Silver100/SilverMicro only --
// separate from the generic single-timeframe Metals-AI Pro score above (see
// backend app/services/mcx_silver_strategy_service.py). Reuses NgScoreCategory/
// NgScoreCheck since the backend's _check/_category helpers produce the exact
// same shape.

export type SilverStrategyContract = 'SILVER100' | 'SILVERMICRO'

export type SilverStrategyScore = {
  contract: SilverStrategyContract
  direction: 'BUY' | 'SELL'
  trend: 'bullish' | 'bearish' | 'neutral'
  trend_matches_direction: boolean
  price: number
  score_pct: number
  verdict: 'STRONG' | 'TRADE' | 'WATCH' | 'NO_TRADE'
  signal_label: string
  points_earned: number
  points_available: number
  categories: NgScoreCategory[]
  prev_day: { high: number; low: number; close: number } | null
  entry: {
    as_of: string
    entry_price: number
    stop_loss: number
    stop_loss_distance: number
    atr_multiplier: number
    target_1: number
    target_1_exit_pct: number
    target_2: number
    target_2_exit_pct: number
    risk_reward: number | null
    breakeven_after_target_1: boolean
  }
  position_sizing: {
    capital: number
    risk_pct: number
    risk_amount: number
    suggested_quantity: number
  }
  candles_used: { '1h': number; '15m': number; '5m': number }
  reasoning: {
    trend_reason: string
    setup_reason: string
    confirmation_reason: string
    alternative_scenario: string
    invalidation_level: string
  }
}

export async function getSilverStrategyScore(
  token: string,
  direction: 'BUY' | 'SELL' = 'BUY',
  contract: SilverStrategyContract = 'SILVER100',
  capital = 100000,
  accountRiskPct = 0.5,
): Promise<SilverStrategyScore> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/silver-strategy/score?direction=${direction}&contract=${contract}` +
      `&capital=${capital}&account_risk_pct=${accountRiskPct}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MTS Silver Strategy score')
  }
  return res.json()
}

export type SilverStrategySignal = {
  direction: 'BUY' | 'SELL'
  tradingsymbol: string | null
  score_pct: number | null
  verdict: string | null
  generated_at: string
  entry_price: number
  stop_loss: number
  target_1: number
  target_2: number | null
  target_1_hit: boolean
  target_1_hit_at: string | null
  status: 'OPEN' | 'CLOSED'
  result: 'WIN' | 'LOSS' | 'EXPIRED' | null
  exit_price: number | null
  pnl: number | null
  closed_at: string | null
  days_to_close: number | null
}
export type SilverStrategySignalsResponse = {
  contract: string
  signals: SilverStrategySignal[]
  accuracy: NgSignalAccuracy
}

export async function getSilverStrategySignals(
  token: string,
  contract: SilverStrategyContract = 'SILVER100',
  limit = 50,
): Promise<SilverStrategySignalsResponse> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/silver-strategy/signals?contract=${contract}&limit=${limit}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MTS Silver Strategy signals')
  }
  return res.json()
}

export type SilverRiskStatus = {
  contract: string
  date: string
  trade_count: number
  max_trades_per_day: number
  realized_pnl: number
  max_daily_loss_amount: number
  consecutive_losses: number
  max_consecutive_losses: number
  can_trade: boolean
  blocked_reasons: string[]
  within_session: boolean
  session_note: string
  expiry_protected: boolean
  expiry_note: string
  expiry_date: string
}

export async function getSilverStrategyRiskStatus(
  token: string,
  contract: SilverStrategyContract = 'SILVER100',
): Promise<SilverRiskStatus> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/silver-strategy/risk-status?contract=${contract}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MTS Silver Strategy risk status')
  }
  return res.json()
}

// Backtests this user's own real logged signals -- see
// run_silver_strategy_backtest's docstring (backend) for why this isn't a
// historical-candle re-simulation. References BacktestMetrics, defined
// further below alongside the AI Strategy Lab types it's shared with.
export type SilverStrategyBacktest = {
  contract: string
  full_metrics: BacktestMetrics
  equity_curve: { time: string; equity: number }[]
  drawdown_curve: { time: string; drawdown_pct: number }[]
  trades: {
    entry_time: string
    exit_time: string
    signal: 'BUY' | 'SELL'
    entry_price: number
    exit_price: number
    quantity: number
    pnl: number
    pnl_pct: number
    exit_reason: string
  }[]
  total_trades: number
}

export async function getSilverStrategyBacktest(
  token: string,
  contract: SilverStrategyContract = 'SILVER100',
  capital = 100000,
): Promise<SilverStrategyBacktest> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/silver-strategy/backtest?contract=${contract}&capital=${capital}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MTS Silver Strategy backtest')
  }
  return res.json()
}

// ── MTS Gold Strategy ─────────────────────────────────────────────────────────
//
// Multi-timeframe (1H/15M/5M) scorer for MCX Gold/GoldMini/GoldTen/
// GoldGuinea/GoldPetal -- sibling to MTS Silver Strategy above (see backend
// app/services/mcx_gold_strategy_service.py).

export type GoldStrategyContract = 'GOLD' | 'GOLDMINI' | 'GOLDTEN' | 'GOLDGUINEA' | 'GOLDPETAL'

export type GoldStrategyScore = {
  contract: GoldStrategyContract
  direction: 'BUY' | 'SELL'
  trend: 'bullish' | 'bearish' | 'neutral'
  trend_matches_direction: boolean
  price: number
  score_pct: number
  verdict: 'STRONG' | 'TRADE' | 'WATCH' | 'NO_TRADE'
  signal_label: string
  points_earned: number
  points_available: number
  categories: NgScoreCategory[]
  prev_day: { high: number; low: number; close: number } | null
  entry: {
    as_of: string
    entry_price: number
    stop_loss: number
    stop_loss_distance: number
    atr_multiplier: number
    target_1: number
    target_1_exit_pct: number
    target_2: number
    target_2_exit_pct: number
    risk_reward: number | null
    breakeven_after_target_1: boolean
  }
  position_sizing: {
    capital: number
    risk_pct: number
    risk_amount: number
    suggested_quantity: number
  }
  candles_used: { '1h': number; '15m': number; '5m': number }
  reasoning: {
    trend_reason: string
    setup_reason: string
    confirmation_reason: string
    alternative_scenario: string
    invalidation_level: string
  }
}

export async function getGoldStrategyScore(
  token: string,
  direction: 'BUY' | 'SELL' = 'BUY',
  contract: GoldStrategyContract = 'GOLD',
  capital = 100000,
  accountRiskPct = 0.5,
): Promise<GoldStrategyScore> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/gold-strategy/score?direction=${direction}&contract=${contract}` +
      `&capital=${capital}&account_risk_pct=${accountRiskPct}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MTS Gold Strategy score')
  }
  return res.json()
}

export type GoldStrategySignal = {
  direction: 'BUY' | 'SELL'
  tradingsymbol: string | null
  score_pct: number | null
  verdict: string | null
  generated_at: string
  entry_price: number
  stop_loss: number
  target_1: number
  target_2: number | null
  target_1_hit: boolean
  target_1_hit_at: string | null
  status: 'OPEN' | 'CLOSED'
  result: 'WIN' | 'LOSS' | 'EXPIRED' | null
  exit_price: number | null
  pnl: number | null
  closed_at: string | null
  days_to_close: number | null
}
export type GoldStrategySignalsResponse = {
  contract: string
  signals: GoldStrategySignal[]
  accuracy: NgSignalAccuracy
}

export async function getGoldStrategySignals(
  token: string,
  contract: GoldStrategyContract = 'GOLD',
  limit = 50,
): Promise<GoldStrategySignalsResponse> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/gold-strategy/signals?contract=${contract}&limit=${limit}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MTS Gold Strategy signals')
  }
  return res.json()
}

export type GoldRiskStatus = {
  contract: string
  date: string
  trade_count: number
  max_trades_per_day: number
  realized_pnl: number
  max_daily_loss_amount: number
  consecutive_losses: number
  max_consecutive_losses: number
  can_trade: boolean
  blocked_reasons: string[]
  within_session: boolean
  session_note: string
  expiry_protected: boolean
  expiry_note: string
  expiry_date: string
}

export async function getGoldStrategyRiskStatus(
  token: string,
  contract: GoldStrategyContract = 'GOLD',
): Promise<GoldRiskStatus> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/gold-strategy/risk-status?contract=${contract}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MTS Gold Strategy risk status')
  }
  return res.json()
}

// Backtests this user's own real logged signals -- see
// run_gold_strategy_backtest's docstring (backend) for why this isn't a
// historical-candle re-simulation.
export type GoldStrategyBacktest = {
  contract: string
  full_metrics: BacktestMetrics
  equity_curve: { time: string; equity: number }[]
  drawdown_curve: { time: string; drawdown_pct: number }[]
  trades: {
    entry_time: string
    exit_time: string
    signal: 'BUY' | 'SELL'
    entry_price: number
    exit_price: number
    quantity: number
    pnl: number
    pnl_pct: number
    exit_reason: string
  }[]
  total_trades: number
}

export async function getGoldStrategyBacktest(
  token: string,
  contract: GoldStrategyContract = 'GOLD',
  capital = 100000,
): Promise<GoldStrategyBacktest> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/gold-strategy/backtest?contract=${contract}&capital=${capital}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MTS Gold Strategy backtest')
  }
  return res.json()
}

// ── MTS Natural Gas Strategy ─────────────────────────────────────────────────
// Named "GasStrategy" (not "NgStrategy") to avoid colliding with the existing
// Ng*-prefixed types already used for the base Natural Gas dashboard
// (NgQuote, NgAiScore, NgTrendLadder, etc.).

export type GasStrategyContract = 'NGMINI'

export type GasStrategyScore = {
  contract: GasStrategyContract
  direction: 'BUY' | 'SELL'
  trend: 'bullish' | 'bearish' | 'neutral'
  trend_matches_direction: boolean
  price: number
  score_pct: number
  verdict: 'STRONG' | 'TRADE' | 'WATCH' | 'NO_TRADE'
  signal_label: string
  points_earned: number
  points_available: number
  categories: NgScoreCategory[]
  prev_day: { high: number; low: number; close: number } | null
  entry: {
    as_of: string
    entry_price: number
    stop_loss: number
    stop_loss_distance: number
    atr_multiplier: number
    target_1: number
    target_1_exit_pct: number
    target_2: number
    target_2_exit_pct: number
    risk_reward: number | null
    breakeven_after_target_1: boolean
  }
  position_sizing: {
    capital: number
    risk_pct: number
    risk_amount: number
    suggested_quantity: number
  }
  candles_used: { '1h': number; '15m': number; '5m': number }
  reasoning: {
    trend_reason: string
    setup_reason: string
    confirmation_reason: string
    alternative_scenario: string
    invalidation_level: string
  }
}

export async function getGasStrategyScore(
  token: string,
  direction: 'BUY' | 'SELL' = 'BUY',
  contract: GasStrategyContract = 'NGMINI',
  capital = 100000,
  accountRiskPct = 0.5,
): Promise<GasStrategyScore> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/ng-strategy/score?direction=${direction}&contract=${contract}` +
      `&capital=${capital}&account_risk_pct=${accountRiskPct}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MTS Natural Gas Strategy score')
  }
  return res.json()
}

export type GasStrategySignal = {
  direction: 'BUY' | 'SELL'
  tradingsymbol: string | null
  score_pct: number | null
  verdict: string | null
  generated_at: string
  entry_price: number
  stop_loss: number
  target_1: number
  target_2: number | null
  target_1_hit: boolean
  target_1_hit_at: string | null
  status: 'OPEN' | 'CLOSED'
  result: 'WIN' | 'LOSS' | 'EXPIRED' | null
  exit_price: number | null
  pnl: number | null
  closed_at: string | null
  days_to_close: number | null
}
export type GasStrategySignalsResponse = {
  contract: string
  signals: GasStrategySignal[]
  accuracy: NgSignalAccuracy
}

export async function getGasStrategySignals(
  token: string,
  contract: GasStrategyContract = 'NGMINI',
  limit = 50,
): Promise<GasStrategySignalsResponse> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/ng-strategy/signals?contract=${contract}&limit=${limit}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MTS Natural Gas Strategy signals')
  }
  return res.json()
}

export type GasRiskStatus = {
  contract: string
  date: string
  trade_count: number
  max_trades_per_day: number
  realized_pnl: number
  max_daily_loss_amount: number
  consecutive_losses: number
  max_consecutive_losses: number
  can_trade: boolean
  blocked_reasons: string[]
  within_session: boolean
  session_note: string
  expiry_protected: boolean
  expiry_note: string
  expiry_date: string
}

export async function getGasStrategyRiskStatus(
  token: string,
  contract: GasStrategyContract = 'NGMINI',
): Promise<GasRiskStatus> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/ng-strategy/risk-status?contract=${contract}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MTS Natural Gas Strategy risk status')
  }
  return res.json()
}

export type GasStrategyBacktest = {
  contract: string
  full_metrics: BacktestMetrics
  equity_curve: { time: string; equity: number }[]
  drawdown_curve: { time: string; drawdown_pct: number }[]
  trades: {
    entry_time: string
    exit_time: string
    signal: 'BUY' | 'SELL'
    entry_price: number
    exit_price: number
    quantity: number
    pnl: number
    pnl_pct: number
    exit_reason: string
  }[]
  total_trades: number
}

export async function getGasStrategyBacktest(
  token: string,
  contract: GasStrategyContract = 'NGMINI',
  capital = 100000,
): Promise<GasStrategyBacktest> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/ng-strategy/backtest?contract=${contract}&capital=${capital}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MTS Natural Gas Strategy backtest')
  }
  return res.json()
}

// ── MCX Cross-Instrument Correlation ──────────────────────────────────────────

export type McxCorrelation = {
  symbols: string[]
  matrix: number[][]
  sample_size: number
  interval: string
  window_days: number
}

export async function getMcxCorrelation(
  token: string,
  contracts: string[] = ['GOLDGUINEA', 'SILVER100', 'NGMINI'],
  days = 30,
): Promise<McxCorrelation> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/correlation/?contracts=${contracts.join(',')}&days=${days}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch MCX correlation')
  }
  return res.json()
}

// MTS Strategy Dashboard: a My-Trading-Dashboard-style combined heat map +
// signals view across just the three MTS Strategy engines (Gold Guinea,
// Silver100, NG Mini) -- see mcx_strategy_dashboard_service.py (backend).
// Scored live on every request (only 3 contracts, unlike My Trading
// Dashboard's 24-contract cache-backed sweep).
export type StrategyDashboardRow = {
  contract: string
  name: string
  icon: string
  market: 'ng' | 'metals'
  ltp: number | null
  change_pct: number | null
  available: boolean
  score_pct: number | null
  verdict: 'STRONG' | 'TRADE' | 'WATCH' | 'NO_TRADE' | null
  direction: 'BUY' | 'SELL' | null
  signal_label: 'STRONG BUY' | 'BUY' | 'STRONG SELL' | 'SELL' | 'WATCH' | 'NO TRADE' | null
  // Whether the background scheduler job is actually allowed to log a
  // signal (and alert on it) for this contract right now -- null means the
  // check itself failed, not "confirmed clear". A tile can show a tradeable
  // signal_label while can_trade is false (daily trade cap, consecutive-loss
  // pause, or expiry-protection window) -- no alert will fire for it then.
  can_trade: boolean | null
  blocked_reasons: string[]
  entry_price: number | null
  stop_loss: number | null
  target_1: number | null
  target_2: number | null
  risk_reward: number | null
  updated_at: string
}
export type StrategyDashboard = {
  generated_at: string
  ranked: StrategyDashboardRow[]
  total_contracts: number
}

export async function getStrategyDashboard(
  token: string, capital = 100_000, accountRiskPct = 0.5,
): Promise<StrategyDashboard> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/strategy-dashboard?capital=${capital}&account_risk_pct=${accountRiskPct}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch Strategy Dashboard')
  }
  return res.json()
}

export type StrategyDashboardSignal = {
  contract: string
  name: string
  icon: string
  direction: 'BUY' | 'SELL'
  tradingsymbol: string | null
  score_pct: number | null
  verdict: 'STRONG' | 'TRADE' | 'WATCH' | 'NO_TRADE' | null
  generated_at: string
  entry_price: number
  stop_loss: number
  target_1: number
  target_2: number | null
  target_1_hit: boolean
  target_1_hit_at: string | null
  status: 'OPEN' | 'CLOSED'
  result: 'WIN' | 'LOSS' | 'EXPIRED' | null
  exit_price: number | null
  pnl: number | null
  closed_at: string | null
  days_to_close: number | null
}
export type StrategyDashboardAccuracy = { resolved: number; wins: number; accuracy_pct: number | null }
export type StrategyDashboardSignalsResponse = {
  generated_at: string
  signals: StrategyDashboardSignal[]
  accuracy: { GOLDGUINEA: StrategyDashboardAccuracy; SILVER100: StrategyDashboardAccuracy; NGMINI: StrategyDashboardAccuracy }
}

export async function getStrategyDashboardSignals(
  token: string, limit = 200,
): Promise<StrategyDashboardSignalsResponse> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/strategy-dashboard/signals?limit=${limit}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch Strategy Dashboard signals')
  }
  return res.json()
}

// Real backtest metrics (win rate, net P&L, profit factor, Sharpe, max
// drawdown, etc.) per contract, computed from each user's own actually
// closed MTS Strategy signals -- see get_strategy_dashboard_performance
// (backend).
export type StrategyDashboardPerformanceRow = {
  contract: string
  name: string
  icon: string
  total_trades: number
  win_rate_pct: number
  net_pnl: number
  profit_factor: number
  expectancy: number
  max_drawdown_pct: number
  sharpe_ratio: number
  recovery_factor: number
  avg_holding_hours: number
  long_trades: number
  short_trades: number
  long_win_rate_pct: number
  short_win_rate_pct: number
}
export type StrategyDashboardPerformance = {
  generated_at: string
  capital: number
  rows: StrategyDashboardPerformanceRow[]
}

export async function getStrategyDashboardPerformance(
  token: string, capital = 100_000,
): Promise<StrategyDashboardPerformance> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/strategy-dashboard/performance?capital=${capital}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch Strategy Dashboard performance')
  }
  return res.json()
}

// LTP/OHLC/volume/OI plus day/week/month range and (NG only -- see
// get_strategy_dashboard_levels backend docstring) classic floor-trader
// pivot/support/resistance for Gold Guinea, Silver100, and NG Mini.
export type StrategyDashboardLevelsRow = {
  contract: string
  name: string
  icon: string
  ltp: number | null
  open: number | null
  prev_close: number | null
  change_pct: number | null
  volume: number | null
  oi: number | null
  day_high: number | null
  day_low: number | null
  week_high: number | null
  week_low: number | null
  month_high: number | null
  month_low: number | null
  pivot: number | null
  r1: number | null
  s1: number | null
  r2: number | null
  s2: number | null
  updated_at: string
}
export type StrategyDashboardLevels = {
  generated_at: string
  rows: StrategyDashboardLevelsRow[]
}

export async function getStrategyDashboardLevels(token: string): Promise<StrategyDashboardLevels> {
  const res = await fetch(`${BASE}/api/v1/mcx/strategy-dashboard/levels`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch Strategy Dashboard levels')
  }
  return res.json()
}

// Pine Alerts: raw TradingView alertcondition() firings received via the
// /mcx/pine-alerts/webhook receiver -- the ground-truth record of what the
// actual Pine Script running on TradingView's own infrastructure fired,
// alongside (not instead of) this app's own independently computed
// StrategyDashboardSignal. See pine_alerts.py (backend).
export type PineAlert = {
  contract: string
  strategy: string
  signal_type: 'BUY' | 'STRONG BUY' | 'SELL' | 'STRONG SELL' | 'HOLD'
  price: number | null
  message: string
  tv_time: string | null
  received_at: string
}

export async function getPineAlerts(token: string, contract: string, limit = 50): Promise<PineAlert[]> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/pine-alerts?contract=${contract}&limit=${limit}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch Pine Alerts')
  }
  return res.json()
}

// All three contracts' Pine Alerts combined, newest first -- for the MTS
// Strategy Dashboard's own "Pine Alerts" tab (vs getPineAlerts, which is
// scoped to one contract for each dedicated strategy panel).
export async function getAllPineAlerts(token: string, limit = 200): Promise<PineAlert[]> {
  const res = await fetch(
    `${BASE}/api/v1/mcx/pine-alerts?limit=${limit}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch Pine Alerts')
  }
  return res.json()
}

// ── Phase 3: Broker ────────────────────────────────────────────────────────

export async function getBrokerStatus(token: string): Promise<BrokerStatus> {
  const res = await fetch(`${BASE}/api/v1/broker/status`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch broker status')
  return res.json()
}

export async function getZerodhaLoginUrl(token: string): Promise<{ login_url: string }> {
  const res = await fetch(`${BASE}/api/v1/broker/zerodha/login-url`, { headers: authHeaders(token) })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Failed') }
  return res.json()
}

export async function connectZerodha(token: string, request_token: string): Promise<BrokerStatus> {
  const res = await fetch(`${BASE}/api/v1/broker/zerodha/connect`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ request_token }),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Connect failed') }
  return res.json()
}

export async function disconnectBroker(token: string): Promise<BrokerStatus> {
  const res = await fetch(`${BASE}/api/v1/broker/disconnect`, { method: 'POST', headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to disconnect')
  return res.json()
}

export async function activateSimulatedBroker(token: string): Promise<BrokerStatus> {
  const res = await fetch(`${BASE}/api/v1/broker/use-simulated`, { method: 'POST', headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed')
  return res.json()
}

// ── Zerodha unattended auto-login (opt-in) ──────────────────────────────────

export type ZerodhaAutoLoginStatus = {
  configured: boolean
  enabled: boolean
  kite_user_id?: string
  last_auto_login_at?: string | null
  last_auto_login_ok?: boolean | null
}

export async function getZerodhaAutoLoginStatus(token: string): Promise<ZerodhaAutoLoginStatus> {
  const res = await fetch(`${BASE}/api/v1/broker/zerodha/auto-login`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch auto-login status')
  return res.json()
}

export async function saveZerodhaAutoLogin(token: string, body: {
  kite_user_id: string; password: string; totp_secret: string
}): Promise<{ configured: boolean; enabled: boolean }> {
  const res = await fetch(`${BASE}/api/v1/broker/zerodha/auto-login`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Save failed') }
  return res.json()
}

export async function testZerodhaAutoLogin(token: string): Promise<{ connected: boolean }> {
  const res = await fetch(`${BASE}/api/v1/broker/zerodha/auto-login/test`, {
    method: 'POST', headers: authHeaders(token),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Test failed') }
  return res.json()
}

export async function deleteZerodhaAutoLogin(token: string): Promise<{ configured: boolean }> {
  const res = await fetch(`${BASE}/api/v1/broker/zerodha/auto-login`, {
    method: 'DELETE', headers: authHeaders(token),
  })
  if (!res.ok) throw new Error('Failed to remove auto-login credentials')
  return res.json()
}

export async function getUpstoxLoginUrl(token: string): Promise<{ login_url: string; redirect_uri: string }> {
  const res = await fetch(`${BASE}/api/v1/broker/upstox/login-url`, { headers: authHeaders(token) })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Failed') }
  return res.json()
}

export async function connectUpstox(token: string, code: string): Promise<BrokerStatus> {
  const res = await fetch(`${BASE}/api/v1/broker/upstox/connect`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ code }),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Connect failed') }
  return res.json()
}

export async function getAliceBlueLoginUrl(token: string): Promise<{ login_url: string }> {
  const res = await fetch(`${BASE}/api/v1/broker/aliceblue/login-url`, { headers: authHeaders(token) })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Failed') }
  return res.json()
}

export async function connectAliceBlue(token: string, user_id: string, auth_code: string): Promise<BrokerStatus> {
  const res = await fetch(`${BASE}/api/v1/broker/aliceblue/connect`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ user_id, auth_code }),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Connect failed') }
  return res.json()
}

export async function connectDhan(token: string, client_id: string, access_token: string): Promise<BrokerStatus> {
  const res = await fetch(`${BASE}/api/v1/broker/dhan/connect`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ client_id, access_token }),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Connect failed') }
  return res.json()
}

export async function getBrokerPositions(token: string): Promise<BrokerPosition[]> {
  const res = await fetch(`${BASE}/api/v1/broker/positions`, { headers: authHeaders(token) })
  if (!res.ok) return []
  return res.json()
}

// ── Phase 3: Live Trading ───────────────────────────────────────────────────

export async function placeLiveOrder(token: string, body: {
  symbol: string; signal: string; quantity: number; order_type: string;
  price?: number; stop_loss?: number; target?: number; override_reason?: string;
}): Promise<LiveOrder> {
  const res = await fetch(`${BASE}/api/v1/live/orders`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Order failed') }
  return res.json()
}

export async function listLiveOrders(token: string): Promise<LiveOrder[]> {
  const res = await fetch(`${BASE}/api/v1/live/orders`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch orders')
  return res.json()
}

export async function cancelLiveOrder(token: string, brokerOrderId: string): Promise<void> {
  const res = await fetch(`${BASE}/api/v1/live/orders/${encodeURIComponent(brokerOrderId)}`, {
    method: 'DELETE', headers: authHeaders(token),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Cancel failed') }
}

export async function getLivePositions(token: string): Promise<LivePosition[]> {
  const res = await fetch(`${BASE}/api/v1/live/positions`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch positions')
  return res.json()
}

// ── Phase 4: ML ────────────────────────────────────────────────────────────

export async function predictBatch(token: string, symbols: string[]): Promise<MLPrediction[]> {
  const res = await fetch(`${BASE}/api/v1/ml/predict/batch`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ symbols }),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Prediction failed') }
  return res.json()
}

// ── Phase 4: Admin ──────────────────────────────────────────────────────────

export async function getAdminStats(token: string): Promise<AdminStats> {
  const res = await fetch(`${BASE}/api/v1/admin/stats`, { headers: authHeaders(token) })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Forbidden') }
  return res.json()
}

export async function listAdminUsers(token: string): Promise<AdminUser[]> {
  const res = await fetch(`${BASE}/api/v1/admin/users`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Forbidden')
  return res.json()
}

export async function updateAdminUser(
  token: string, userId: string, body: { role?: string; is_active?: boolean }
): Promise<AdminUser> {
  const res = await fetch(`${BASE}/api/v1/admin/users/${userId}`, {
    method: 'PATCH', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Update failed') }
  return res.json()
}

export async function createAdminUser(
  token: string, body: { email: string; full_name: string; password: string; role: string }
): Promise<AdminUser> {
  const res = await fetch(`${BASE}/api/v1/admin/users`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Create failed') }
  return res.json()
}

export async function listEmailRecipients(token: string): Promise<EmailRecipient[]> {
  const res = await fetch(`${BASE}/api/v1/admin/email-list`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to load email list')
  return res.json()
}

export async function addEmailRecipient(
  token: string, email: string, label: string
): Promise<EmailRecipient> {
  const res = await fetch(`${BASE}/api/v1/admin/email-list`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, label }),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Add failed') }
  return res.json()
}

export async function removeEmailRecipient(token: string, id: string): Promise<void> {
  const res = await fetch(`${BASE}/api/v1/admin/email-list/${id}`, {
    method: 'DELETE', headers: authHeaders(token),
  })
  if (!res.ok) throw new Error('Remove failed')
}

export async function toggleEmailRecipient(token: string, id: string): Promise<EmailRecipient> {
  const res = await fetch(`${BASE}/api/v1/admin/email-list/${id}/toggle`, {
    method: 'PATCH', headers: authHeaders(token),
  })
  if (!res.ok) throw new Error('Toggle failed')
  return res.json()
}

// ── Liquidity Flow (Smart Money Concepts analytics) ──────────────────────────

export type LiquiditySwing = { kind: 'high' | 'low'; index: number; price: number; time: number; confirm_index: number }
export type LiquidityStructureEvent = {
  kind: 'BOS_UP' | 'BOS_DOWN' | 'CHOCH_UP' | 'CHOCH_DOWN'
  index: number; time: number; level: number; close: number; origin_index: number | null
}
export type LiquidityOrderBlock = {
  side: 'bullish' | 'bearish'; index: number; time: number; top: number; bottom: number
  status: 'active' | 'mitigated'; source_event: string
}
export type LiquidityPool = {
  side: 'buy_side' | 'sell_side'; level: number; touches: number; last_index: number; last_time: number
}
export type LiquiditySweep = {
  side: 'bullish' | 'bearish'; index: number; time: number; level: number; wick_extreme: number
}
export type LiquidityRecommendation = {
  signal: 'BUY' | 'SELL' | 'HOLD'
  confidence: number
  entry_price: number
  stop_loss: number
  target: number
  risk_reward_ratio: number
  holding_period: string
  explanation: string
  net_score: number
  bullish_score: number
  bearish_score: number
}
export type LiquidityFlowResult = {
  symbol: string
  interval: '1d' | '1h'
  last_close: number
  atr: number
  n_bars: number
  trend: 'bullish' | 'bearish' | 'undefined'
  structure_events: LiquidityStructureEvent[]
  order_blocks: LiquidityOrderBlock[]
  liquidity_pools: LiquidityPool[]
  sweeps: LiquiditySweep[]
  swing_highs: LiquiditySwing[]
  swing_lows: LiquiditySwing[]
  recommendation: LiquidityRecommendation
  candles: HistoryBar[]
  disclaimer: string
}

export async function getLiquidityFlow(
  token: string,
  symbol: string,
  interval: '1d' | '1h' = '1d',
): Promise<LiquidityFlowResult> {
  const params = new URLSearchParams({ symbol, interval })
  const res = await fetch(`${BASE}/api/v1/liquidity-flow/analyze?${params}`, { headers: authHeaders(token) })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Analysis failed') }
  return res.json()
}

export type LiquidityMtfResult = {
  symbol: string
  confirmation: {
    higher_signal: string; lower_signal: string; higher_trend: string; lower_trend: string
    aligned: boolean; verdict: string; note: string
  }
  daily: { signal: string; confidence: number; trend: string; recommendation: LiquidityRecommendation }
  hourly: { signal: string; confidence: number; trend: string; recommendation: LiquidityRecommendation }
  disclaimer: string
}

export type LiquidityBacktestMetrics = {
  trades: number; wins: number; losses: number; win_rate: number | null; avg_r: number | null
  expectancy_r: number | null; profit_factor: number | null; total_r: number; max_drawdown_r: number
  avg_bars_held: number | null; long: number; short: number
}

export type LiquidityBacktestTrade = {
  side: 'BUY' | 'SELL'; entry_time: number; entry: number; stop: number; target: number
  exit_time: number; exit_price: number; reason: 'stop' | 'target' | 'time'; r_multiple: number; confidence: number
}

export type LiquidityBacktestResult = {
  symbol: string
  interval: '1d' | '1h'
  bars: number
  config: { max_hold_bars: number; slippage_pct: number; warmup: number; entry: string; ambiguous_bar: string }
  metrics: LiquidityBacktestMetrics
  walk_forward: {
    folds: number
    segments: { fold: number; from: number; to: number; bars: number; metrics: LiquidityBacktestMetrics }[]
    positive_expectancy_folds: number
    stability: number
  }
  monte_carlo: { sims?: number; method?: string; final_r_p5?: number; final_r_p50?: number;
    final_r_p95?: number; max_dd_r_p50?: number; max_dd_r_p95?: number; prob_profit?: number }
  trades: LiquidityBacktestTrade[]
  disclaimer: string
}

export type LiquidityScanRow = {
  symbol: string; signal: 'BUY' | 'SELL' | 'HOLD'; confidence: number; entry_price: number
  stop_loss: number; target: number; risk_reward_ratio: number; trend: string; last_close: number; net_score: number
}

export type LiquidityScanResult = {
  universe: string; side: 'bullish' | 'bearish' | 'all'; scanned: number; analysed: number
  failed_count: number; matches: number; results: LiquidityScanRow[]; generated_at: number; disclaimer: string
}

export type LiquidityOrderFlowResult = {
  symbol: string
  interval: '1d' | '1h'
  volume_profile: {
    source: string; note: string; poc: number | null; value_area_high: number | null
    value_area_low: number | null; total_volume: number
    buckets: { low: number; high: number; volume: number }[]
  }
  cvd: { source: string; note: string; series: { time: number; delta: number; cvd: number }[] }
  footprint: { source: string; available: boolean; reason: string }
  bid_ask_imbalance: { source: string; available: boolean; reason: string }
  open_interest: { source: string; available: boolean; reason: string }
  disclaimer: string
}

export type LiquidityIntelligenceResult = {
  symbol: string
  interval: '1d' | '1h'
  signal: 'BUY' | 'SELL' | 'HOLD'
  base_signal: 'BUY' | 'SELL' | 'HOLD'
  confidence: number
  entry_price: number
  stop_loss: number
  target: number
  risk_reward_ratio: number
  holding_period: string
  explanation: string
  confluence: {
    score: number
    direction: 'long' | 'short'
    factors: { name: string; weight: number; present: boolean; detail: string }[]
  }
  gates: { name: string; passed: boolean; applies: boolean; detail: string }[]
  volatility: { atr: number; atr_pct: number }
  sizing: {
    quantity: number
    notional: number
    risk_amount: number
    risk_budget: number
    capped_by_capital: boolean
  } | null
  disclaimer: string
}

async function liquidityGet<T>(token: string, path: string, params: Record<string, string>): Promise<T> {
  const qs = new URLSearchParams(params)
  const res = await fetch(`${BASE}/api/v1/liquidity-flow/${path}?${qs}`, { headers: authHeaders(token) })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Request failed') }
  return res.json()
}

export const getLiquidityMtf = (token: string, symbol: string) =>
  liquidityGet<LiquidityMtfResult>(token, 'mtf', { symbol })

export const getLiquidityIntelligence = (
  token: string,
  symbol: string,
  interval: '1d' | '1h' = '1d',
  capital?: number,
) => {
  const params: Record<string, string> = { symbol, interval }
  if (capital && capital > 0) params.capital = String(capital)
  return liquidityGet<LiquidityIntelligenceResult>(token, 'intelligence', params)
}

export const getLiquidityBacktest = (token: string, symbol: string, interval: '1d' | '1h' = '1d') =>
  liquidityGet<LiquidityBacktestResult>(token, 'backtest', { symbol, interval })

export const getLiquidityScan = (
  token: string,
  universe: 'nifty50' | 'nifty100' | 'nifty200',
  side: 'bullish' | 'bearish' | 'all' = 'all',
) => liquidityGet<LiquidityScanResult>(token, 'scan', { universe, side, limit: '20' })

export const getLiquidityOrderFlow = (token: string, symbol: string, interval: '1d' | '1h' = '1d') =>
  liquidityGet<LiquidityOrderFlowResult>(token, 'order-flow', { symbol, interval })

// ── Market Pulse ───────────────────────────────────────────────────────────

export async function getMarketPulse(
  token: string,
  sector: string = 'all',
  buyCount: number = 10,
  sellCount: number = 5,
): Promise<MarketPulseResult> {
  const params = new URLSearchParams({ sector, buy_count: String(buyCount), sell_count: String(sellCount) })
  const res = await fetch(`${BASE}/api/v1/market-pulse/scan?${params}`, { headers: authHeaders(token) })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Scan failed') }
  return res.json()
}

// ── Research Agent ─────────────────────────────────────────────────────────

export async function marketScan(
  token: string,
  filter: string = 'both',
  universe: string = 'nifty50',
  limit: number = 20,
): Promise<ScanResult[]> {
  const url = `${BASE}/api/v1/research/scan?filter_type=${filter}&universe=${universe}&limit=${limit}`
  const res = await fetch(url, { headers: authHeaders(token) })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Scan failed') }
  return res.json()
}

// ─────────────────────────────────────────────────────────────────────────────

export async function cancelTrade(token: string, tradeId: string): Promise<Trade> {
  const res = await fetch(`${BASE}/api/v1/paper/trades/${tradeId}/cancel`, {
    method: 'POST',
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function closeTrade(token: string, tradeId: string, exitPrice?: number): Promise<Trade> {
  const qs = exitPrice != null ? `?exit_price=${exitPrice}` : ''
  const res = await fetch(`${BASE}/api/v1/paper/trades/${tradeId}/close${qs}`, {
    method: 'POST',
    headers: authHeaders(token),
  })
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw new Error((data as { detail?: string }).detail ?? 'Failed to close trade')
  }
  return res.json()
}

// ── Auth profile ──────────────────────────────────────────────────────────────

export async function changePassword(
  token: string,
  currentPassword: string,
  newPassword: string,
): Promise<void> {
  const res = await fetch(`${BASE}/api/v1/auth/change-password`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to change password')
  }
}

export async function updateProfile(token: string, fullName: string): Promise<User> {
  const res = await fetch(`${BASE}/api/v1/auth/me`, {
    method: 'PATCH',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ full_name: fullName }),
  })
  if (!res.ok) throw new Error('Failed to update profile')
  return res.json()
}

// ── Risk config ───────────────────────────────────────────────────────────────

export async function updateRiskConfig(
  token: string,
  patch: Partial<RiskConfig>,
): Promise<RiskConfig> {
  const res = await fetch(`${BASE}/api/v1/risk/config`, {
    method: 'PATCH',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  })
  if (!res.ok) throw new Error('Failed to update risk config')
  return res.json()
}

// ── Stock search ──────────────────────────────────────────────────────────────

export type StockSearchResult = {
  symbol: string
  name: string
  sector: string
  exchange: string
}

// ── AI signal history ─────────────────────────────────────────────────────────

export type AISignalRecord = {
  id: string
  symbol: string
  signal: string
  confidence: number
  entry_price: number
  stop_loss: number
  target: number
  risk_reward_ratio: number
  holding_period: string
  explanation: string
  engine: string
  created_at: string
}

export async function getAIHistory(
  token: string,
  symbol?: string,
  limit = 50,
): Promise<AISignalRecord[]> {
  const params = new URLSearchParams({ limit: String(limit) })
  if (symbol) params.set('symbol', symbol)
  const res = await fetch(`${BASE}/api/v1/ai/history?${params}`, {
    headers: authHeaders(token),
  })
  if (!res.ok) return []
  return res.json()
}

export async function searchStocks(
  token: string,
  q: string,
): Promise<StockSearchResult[]> {
  if (q.trim().length < 2) return []
  const res = await fetch(
    `${BASE}/api/v1/scanner/search?q=${encodeURIComponent(q)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) return []
  return res.json()
}

// ── API Keys ─────────────────────────────────────────────────────────────────

export type ApiKey = {
  id: string
  name: string
  key_prefix: string
  created_at: string
  last_used_at: string | null
}

export type CreatedApiKey = ApiKey & { raw_key: string }

export async function createApiKey(token: string, name: string): Promise<CreatedApiKey> {
  const res = await fetch(`${BASE}/api/v1/auth/api-keys`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ name }),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function listApiKeys(token: string): Promise<ApiKey[]> {
  const res = await fetch(`${BASE}/api/v1/auth/api-keys`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function revokeApiKey(token: string, keyId: string): Promise<void> {
  const res = await fetch(`${BASE}/api/v1/auth/api-keys/${keyId}`, {
    method: 'DELETE',
    headers: authHeaders(token),
  })
  if (!res.ok && res.status !== 204) throw new Error(await res.text())
}

// ── Usage metering ───────────────────────────────────────────────────────────

export type UsageInfo = {
  tier: string
  calls_today: number
  limit: number
  remaining: number
}

export async function getUsage(token: string): Promise<UsageInfo> {
  const res = await fetch(`${BASE}/api/v1/usage/me`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

// ── Ensemble signal ──────────────────────────────────────────────────────────

export type EnsembleSignal = {
  symbol: string
  consensus: {
    signal: 'BUY' | 'SELL' | 'HOLD'
    confidence: number
    entry_price: number
    stop_loss: number
    target: number
    risk_reward_ratio: number
    holding_period: string
    explanation: string
  }
  engines: {
    local?: {
      signal: string
      confidence: number
      entry_price: number
      stop_loss: number
      target: number
      explanation: string
    }
    ml?: {
      prediction: string
      probability: number
      accuracy_cv: number
      top_features: Record<string, number>
    }
    claude?: {
      signal: string
      confidence: number
      explanation: string
    }
  }
}

// ── Discovery Engine ─────────────────────────────────────────────────────────

export type StockScore = {
  id: string
  symbol: string
  name: string
  score: number
  signal: 'STRONG_BUY' | 'BUY' | 'WATCH' | 'NEUTRAL' | 'SELL' | 'STRONG_SELL'
  confidence: number
  entry_price: number
  stop_loss: number
  targets: number[]
  holding_period: string
  risk_reward_ratio: number
  technical_score: number
  news_score: number
  ml_score: number
  social_score: number
  patterns: string[]
  explanation: string
  scanned_at: string
  sector: string
}

export type DiscoveryStatus = {
  last_scan_at: string | null
  next_scan_at: string | null
  stocks_scanned: number
  is_running: boolean
  scheduler_active: boolean
  universe_size: number
  social_providers: Record<string, boolean>
}

export type DiscoveryNewsItem = {
  id: string
  title: string
  source: string
  url: string
  published_at: string
  sentiment_score: number
  mentioned_symbols: string[]
  summary: string
}

export async function getTopPicks(
  token: string,
  limit = 20,
  signal?: string,
  minScore = 0,
): Promise<StockScore[]> {
  const params = new URLSearchParams({ limit: String(limit), min_score: String(minScore) })
  if (signal) params.set('signal', signal)
  const res = await fetch(`${BASE}/api/v1/discovery/top-picks?${params}`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function getDiscoveryStatus(token: string): Promise<DiscoveryStatus> {
  const res = await fetch(`${BASE}/api/v1/discovery/status`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function getDiscoveryNews(
  token: string,
  symbol?: string,
  limit = 50,
): Promise<DiscoveryNewsItem[]> {
  const params = new URLSearchParams({ limit: String(limit) })
  if (symbol) params.set('symbol', symbol)
  const res = await fetch(`${BASE}/api/v1/discovery/news?${params}`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function triggerDiscoveryScan(
  token: string,
): Promise<{ message: string; started: boolean }> {
  const res = await fetch(`${BASE}/api/v1/discovery/scan`, {
    method: 'POST',
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

// ── Report History ─────────────────────────────────────────────────────────

export type ReportSummary = {
  id: string
  generated_at: string
  scanned_count: number
  picks_count: number
  signal_summary: Record<string, number>
}

export type ReportPick = {
  symbol: string
  name: string
  signal: string
  score: number
  entry_price: number
  stop_loss: number
  targets: number[]
  target: number | null
  risk_reward_ratio: number
  holding_period: string
  patterns: string[]
  confidence: number
}

export type ReportDetail = ReportSummary & { picks: ReportPick[] }

export type PerformancePick = ReportPick & {
  targets: number[]
  target_pcts: number[]
  current_price: number | null
  pnl_pct: number | null
  status: 'TARGET_HIT' | 'STOP_HIT' | 'ABOVE_ENTRY' | 'BELOW_ENTRY' | 'AT_ENTRY' | 'NO_DATA'
}

export type ReportPerformance = {
  id: string
  generated_at: string
  scanned_count: number
  picks: PerformancePick[]
}

export async function listReportHistory(
  token: string,
  limit = 30,
  skip = 0,
  fromDate?: string,
  toDate?: string,
): Promise<ReportSummary[]> {
  const params = new URLSearchParams({ limit: String(limit), skip: String(skip) })
  if (fromDate) params.set('from_date', fromDate)
  if (toDate) params.set('to_date', toDate)
  const res = await fetch(`${BASE}/api/v1/discovery/reports?${params}`, {
    headers: authHeaders(token),
  })
  if (!res.ok) return []
  return res.json()
}

export async function countReports(token: string, fromDate?: string, toDate?: string): Promise<number> {
  const params = new URLSearchParams()
  if (fromDate) params.set('from_date', fromDate)
  if (toDate) params.set('to_date', toDate)
  const res = await fetch(`${BASE}/api/v1/discovery/reports/count?${params}`, {
    headers: authHeaders(token),
  })
  if (!res.ok) return 0
  const d = await res.json()
  return d.total ?? 0
}

export async function getReportDetail(token: string, reportId: string): Promise<ReportDetail | null> {
  const res = await fetch(`${BASE}/api/v1/discovery/reports/${reportId}`, {
    headers: authHeaders(token),
  })
  if (!res.ok) return null
  return res.json()
}

export async function getReportPerformance(token: string, reportId: string): Promise<ReportPerformance | null> {
  const res = await fetch(`${BASE}/api/v1/discovery/reports/${reportId}/performance`, {
    headers: authHeaders(token),
  })
  if (!res.ok) return null
  return res.json()
}

export async function sendReportNow(token: string): Promise<{ message: string }> {
  const res = await fetch(`${BASE}/api/v1/discovery/send-report`, {
    method: 'POST',
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function getEnsembleSignal(token: string, symbol: string): Promise<EnsembleSignal> {
  const res = await fetch(`${BASE}/api/v1/ai/ensemble/${encodeURIComponent(symbol)}`, {
    method: 'POST',
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

// ── Forecast types ────────────────────────────────────────────────────────────

export type ModelForecast = {
  model: string
  predicted_price: number
  change_pct: number
  confidence: number
  direction: 'UP' | 'DOWN' | 'FLAT'
}

export type HorizonForecast = {
  horizon: string
  horizon_days: number
  target_date: string
  ensemble_price: number
  ensemble_change_pct: number
  lower_bound: number
  upper_bound: number
  direction: 'UP' | 'DOWN' | 'FLAT'
  models: ModelForecast[]
}

export type ForecastResult = {
  id: string
  symbol: string
  name: string
  current_price: number
  prev_close: number
  day_change_pct: number
  week_change_pct: number
  high_52w: number
  low_52w: number
  volume: number
  avg_volume: number
  forecasts: HorizonForecast[]
  agent_analysis: string
  generated_at: string
}

export type ForecastAccuracyRecord = {
  symbol: string
  horizon: string
  model: string
  predicted_price: number
  predicted_change_pct: number
  direction: string
  base_price: number
  target_date: string
  generated_at: string
  actual_price: number | null
  error_pct: number | null
  direction_correct: boolean | null
}

export async function getForecast(token: string, symbol: string): Promise<ForecastResult> {
  const res = await fetch(`${BASE}/api/v1/forecast/${encodeURIComponent(symbol)}`, {
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

// ── Dashboard market overview ─────────────────────────────────────────────────

export type IndexQuote = {
  symbol: string
  name: string
  price: number
  change: number
  change_pct: number
  high: number
  low: number
}

export type EconomicEvent = {
  date: string
  event: string
  category: 'rbi' | 'market' | 'results' | 'budget'
}

export type MarketOverviewData = {
  indices: IndexQuote[]
  global: IndexQuote[]
  economic_events: EconomicEvent[]
  fetched_at: number
}

export async function getMarketOverview(token: string): Promise<MarketOverviewData> {
  const res = await fetch(`${BASE}/api/v1/dashboard/market-overview`, {
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

// ── Market Scanner ────────────────────────────────────────────────────────────

export type ScanCatalogItem = {
  id: string
  name: string
  category: string
  available: boolean
  desc: string
}

export type ScanResultItem = {
  symbol: string
  name: string
  sector: string
  cmp: number
  change_pct: number
  volume: number
  vol_ratio: number
  rsi: number
  key_metric: string
  signal: string
}

export type ScanResponse = {
  scan_id: string
  name: string
  results: ScanResultItem[]
  count: number
  available: boolean
  note: string | null
  universe?: number
  scanned_at: number | null
  cached: boolean
}

export async function getScanCatalog(token: string): Promise<ScanCatalogItem[]> {
  const res = await fetch(`${BASE}/api/v1/scanner/scan-catalog`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function runMarketScan(token: string, scanType: string, limit = 25): Promise<ScanResponse> {
  const res = await fetch(
    `${BASE}/api/v1/scanner/market-scan?scan_type=${encodeURIComponent(scanType)}&limit=${limit}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function getForecastHistory(
  token: string,
  symbol: string,
  horizon?: string,
  limit = 30,
): Promise<ForecastAccuracyRecord[]> {
  const params = new URLSearchParams({ limit: String(limit) })
  if (horizon) params.set('horizon', horizon)
  const res = await fetch(
    `${BASE}/api/v1/forecast/${encodeURIComponent(symbol)}/history?${params}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

// ── Stock of the Day ──────────────────────────────────────────────────────────

export type StockOfDay = {
  id: string | null
  date: string
  generated_at: string
  symbol: string
  name: string
  sector: string
  discovery_score: number
  discovery_signal: string
  scanner_hits: string[]
  forecast_direction: string
  composite_score: number
  confidence: number
  entry_price: number
  stop_loss: number
  target: number
  risk_reward: number
  holding_period: string
  explanation: string
  auto_traded: boolean
  paper_trade_id: string | null
  quantity: number
  status: 'WATCHING' | 'TRADING' | 'TARGET_HIT' | 'STOP_HIT' | 'EXPIRED'
  exit_price: number | null
  exit_time: string | null
  ltp?: number | null
  pnl_amount?: number | null
  pnl_pct: number | null
  outcome: 'WIN' | 'LOSS' | 'NEUTRAL' | null
}

export type SotDJournalEntry = {
  _id: string
  date: string
  event: string
  details: Record<string, unknown>
  logged_at: string
}

export async function getSotDToday(token: string): Promise<{ data: StockOfDay | null; today: string }> {
  const res = await fetch(`${BASE}/api/v1/stock-of-day/today`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function getSotDHistory(token: string, limit = 30): Promise<StockOfDay[]> {
  const res = await fetch(
    `${BASE}/api/v1/stock-of-day/history?limit=${limit}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function getSotDJournal(token: string, dateStr: string): Promise<SotDJournalEntry[]> {
  const res = await fetch(
    `${BASE}/api/v1/stock-of-day/journal/${encodeURIComponent(dateStr)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) return []
  return res.json()
}

export async function triggerSotDGenerate(token: string): Promise<StockOfDay> {
  const res = await fetch(`${BASE}/api/v1/stock-of-day/generate`, {
    method: 'POST',
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export type SotDSettings = {
  auto_trade_enabled: boolean
  threshold: number
  max_daily_trades: number
  market_hours_only: boolean
  paper_trade_quantity: number
  quantity_type: 'qty' | 'pct'
  paper_capital: number
}

export async function getSotDSettings(token: string): Promise<SotDSettings> {
  const res = await fetch(`${BASE}/api/v1/stock-of-day/settings`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function updateSotDSettings(token: string, cfg: SotDSettings): Promise<SotDSettings> {
  const res = await fetch(`${BASE}/api/v1/stock-of-day/settings`, {
    method: 'PUT',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(cfg),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

// ── Phase 5: Strategy Builder ─────────────────────────────────────────────────

export type StrategyCondition = {
  indicator: string
  operator: string
  value: number
}

export type Strategy = {
  id: string
  name: string
  user_id: string
  action: 'BUY' | 'SELL'
  conditions: StrategyCondition[]
  description: string
  is_active: boolean
  created_at: string
}

export type StrategyMeta = {
  indicators: string[]
  operators: string[]
}

export type StrategyBacktestResult = {
  symbol: string
  strategy_name: string
  action: string
  period: string
  total_trades: number
  winners: number
  losers: number
  win_rate_pct: number
  total_return_pct: number
  max_drawdown_pct: number
  sharpe_ratio: number
  trades: { date_in: string; date_out: string; signal: string; entry: number; exit: number; pnl: number; pnl_pct: number }[]
  equity_curve: { date: string; value: number }[]
}

export async function getStrategyMeta(token: string): Promise<StrategyMeta> {
  const res = await fetch(`${BASE}/api/v1/strategy/meta`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function listStrategies(token: string): Promise<Strategy[]> {
  const res = await fetch(`${BASE}/api/v1/strategy`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function createStrategy(token: string, body: {
  name: string; action: string; conditions: StrategyCondition[]; description?: string
}): Promise<Strategy> {
  const res = await fetch(`${BASE}/api/v1/strategy`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Create failed') }
  return res.json()
}

export async function deleteStrategy(token: string, id: string): Promise<void> {
  await fetch(`${BASE}/api/v1/strategy/${id}`, { method: 'DELETE', headers: authHeaders(token) })
}

export async function toggleStrategy(token: string, id: string): Promise<Strategy> {
  const res = await fetch(`${BASE}/api/v1/strategy/${id}/toggle`, {
    method: 'PATCH', headers: authHeaders(token),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function backtestStrategy(token: string, id: string, symbol: string, period = '1y'): Promise<StrategyBacktestResult> {
  const res = await fetch(`${BASE}/api/v1/strategy/${id}/backtest`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ symbol, period }),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Backtest failed') }
  return res.json()
}

// ── Phase 5: Webhooks ─────────────────────────────────────────────────────────

export type WebhookSub = {
  id: string
  name: string
  url: string
  events: string[]
  secret: string
  is_active: boolean
  created_at: string
  last_triggered_at: string | null
  failure_count: number
}

export type WebhookDelivery = {
  webhook_id: string
  event: string
  status_code: number | null
  ok: boolean
  error: string
  delivered_at: string
}

export async function listWebhookEvents(token: string): Promise<string[]> {
  const res = await fetch(`${BASE}/api/v1/webhooks/events`, { headers: authHeaders(token) })
  if (!res.ok) return []
  return res.json()
}

export async function listWebhooks(token: string): Promise<WebhookSub[]> {
  const res = await fetch(`${BASE}/api/v1/webhooks`, { headers: authHeaders(token) })
  if (!res.ok) return []
  return res.json()
}

export async function createWebhook(token: string, body: { name: string; url: string; events: string[] }): Promise<WebhookSub> {
  const res = await fetch(`${BASE}/api/v1/webhooks`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Create failed') }
  return res.json()
}

export async function deleteWebhook(token: string, id: string): Promise<void> {
  await fetch(`${BASE}/api/v1/webhooks/${id}`, { method: 'DELETE', headers: authHeaders(token) })
}

export async function toggleWebhook(token: string, id: string): Promise<WebhookSub> {
  const res = await fetch(`${BASE}/api/v1/webhooks/${id}/toggle`, {
    method: 'PATCH', headers: authHeaders(token),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function listWebhookDeliveries(token: string, id: string): Promise<WebhookDelivery[]> {
  const res = await fetch(`${BASE}/api/v1/webhooks/${id}/deliveries`, { headers: authHeaders(token) })
  if (!res.ok) return []
  return res.json()
}

export type WebhookEventExample = { event: string; data: Record<string, unknown>; timestamp: string }

export async function getWebhookEventExample(token: string, event: string): Promise<WebhookEventExample> {
  const res = await fetch(`${BASE}/api/v1/webhooks/events/${encodeURIComponent(event)}/example`, {
    headers: authHeaders(token),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export type WebhookTestResult = {
  event: string
  sample_payload: Record<string, unknown>
  status_code: number | null
  ok: boolean
  error: string
}

export async function testWebhook(token: string, id: string, event?: string): Promise<WebhookTestResult> {
  const res = await fetch(`${BASE}/api/v1/webhooks/${id}/test`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ event: event ?? null }),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Test failed') }
  return res.json()
}

// ── Phase 5: WebSocket price streaming ───────────────────────────────────────

export type PriceTick = {
  symbol: string
  price: number | null
  change: number
  change_pct: number
  ok: boolean
}

export type PriceStreamMessage =
  | { type: 'tick'; data: PriceTick[] }
  | { type: 'subscribed'; symbols: string[] }
  | { type: 'unsubscribed' }
  | { type: 'pong' }

export function createPriceStream(token: string, onMessage: (msg: PriceStreamMessage) => void): {
  subscribe: (symbols: string[]) => void
  unsubscribe: () => void
  close: () => void
} {
  const wsBase = BASE
    ? BASE.replace(/^http/, 'ws')
    : typeof window !== 'undefined'
      ? `${window.location.protocol === 'https:' ? 'wss' : 'ws'}://${window.location.host}`
      : 'ws://localhost'
  const ws = new WebSocket(`${wsBase}/api/v1/ws/prices?token=${encodeURIComponent(token)}`)

  ws.onmessage = (e) => {
    try { onMessage(JSON.parse(e.data)) } catch { /* ignore */ }
  }

  return {
    subscribe(symbols) {
      const send = () => ws.send(JSON.stringify({ action: 'subscribe', symbols }))
      if (ws.readyState === WebSocket.OPEN) send()
      else ws.addEventListener('open', send, { once: true })
    },
    unsubscribe() {
      if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ action: 'unsubscribe' }))
    },
    close() { ws.close() },
  }
}

// ── Phase 4: Organization / Multi-client SaaS ────────────────────────────────

export type OrgPlanLimits = {
  max_users: number
  max_capital: number
  live_trading: boolean
}

export type OrgData = {
  id: string
  name: string
  plan: 'free' | 'pro' | 'enterprise'
  is_active: boolean
  created_at: string
  member_count: number
  role: 'owner' | 'admin' | 'member'
  limits: OrgPlanLimits
}

export type OrgMember = {
  org_id: string
  user_id: string
  role: string
  joined_at: string
}

export type OrgInvite = {
  org_id: string
  email: string
  invited_by: string
  token: string
  accepted: boolean
  created_at: string
}

export async function getMyOrg(token: string): Promise<OrgData | null> {
  const res = await fetch(`${BASE}/api/v1/org/my`, { headers: authHeaders(token) })
  if (!res.ok) return null
  return res.json()
}

export async function createOrg(token: string, name: string, plan = 'free'): Promise<OrgData> {
  const res = await fetch(`${BASE}/api/v1/org`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, plan }),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Create failed') }
  return res.json()
}

export async function listOrgMembers(token: string): Promise<OrgMember[]> {
  const res = await fetch(`${BASE}/api/v1/org/my/members`, { headers: authHeaders(token) })
  if (!res.ok) return []
  return res.json()
}

export async function listOrgInvites(token: string): Promise<OrgInvite[]> {
  const res = await fetch(`${BASE}/api/v1/org/my/invites`, { headers: authHeaders(token) })
  if (!res.ok) return []
  return res.json()
}

export async function inviteMember(token: string, email: string): Promise<{ email: string; invite_token: string; message: string }> {
  const res = await fetch(`${BASE}/api/v1/org/my/invite`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ email }),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Invite failed') }
  return res.json()
}

export async function revokeInvite(token: string, email: string): Promise<void> {
  await fetch(`${BASE}/api/v1/org/my/invite/${encodeURIComponent(email)}`, {
    method: 'DELETE', headers: authHeaders(token),
  })
}

export async function acceptInvite(token: string, inviteToken: string): Promise<{ joined: boolean; org_id: string }> {
  const res = await fetch(`${BASE}/api/v1/org/accept-invite?token=${encodeURIComponent(inviteToken)}`, {
    method: 'POST', headers: authHeaders(token),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Accept failed') }
  return res.json()
}

export async function updateOrgPlan(token: string, plan: string): Promise<OrgData> {
  const res = await fetch(`${BASE}/api/v1/org/my/plan`, {
    method: 'PATCH', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ plan }),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Update failed') }
  return res.json()
}

export async function listAllOrgs(token: string): Promise<OrgData[]> {
  const res = await fetch(`${BASE}/api/v1/org/admin/all`, { headers: authHeaders(token) })
  if (!res.ok) return []
  return res.json()
}

export async function adminSetOrgPlan(token: string, orgId: string, plan: string): Promise<OrgData> {
  const res = await fetch(`${BASE}/api/v1/org/admin/${orgId}/plan`, {
    method: 'PATCH', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ plan }),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Update failed') }
  return res.json()
}

// ── Market Data Sources ───────────────────────────────────────────────────────

export type MarketSourceInfo = {
  id: string
  name: string
  description: string
  url: string
  priority: number | null
  coverage: string
  delay: string
  official: boolean
  news_only?: boolean
}

export type SourceHealthEntry = {
  source: string
  success: number
  failure: number
  healthy: boolean
  last_error: string
}

export type SourceCompareResult = {
  source: string
  ok: boolean
  price?: number
  change_pct?: number
  volume?: number
  exchange?: string
  error?: string
}

export type MultiSourceQuote = {
  symbol: string
  sources: SourceCompareResult[]
}

export async function getMarketSources(token: string): Promise<MarketSourceInfo[]> {
  const res = await fetch(`${BASE}/api/v1/market-data/sources/list`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function getSourceHealth(token: string): Promise<SourceHealthEntry[]> {
  const res = await fetch(`${BASE}/api/v1/market-data/sources/health`, { headers: authHeaders(token) })
  if (!res.ok) return []
  return res.json()
}

export async function compareQuoteSources(token: string, symbol: string): Promise<MultiSourceQuote> {
  const res = await fetch(
    `${BASE}/api/v1/market-data/sources/compare?symbol=${encodeURIComponent(symbol)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

// ── Phase 6: Notifications ────────────────────────────────────────────────────

export type AppNotification = {
  id: string
  type: string
  title: string
  body: string
  link: string
  read: boolean
  created_at: string
}

export async function listNotifications(token: string): Promise<AppNotification[]> {
  const res = await fetch(`${BASE}/api/v1/notifications`, { headers: authHeaders(token) })
  if (!res.ok) return []
  return res.json()
}

export async function getUnreadCount(token: string): Promise<number> {
  const res = await fetch(`${BASE}/api/v1/notifications/unread-count`, { headers: authHeaders(token) })
  if (!res.ok) return 0
  const data = await res.json()
  return data.count ?? 0
}

export async function markNotificationRead(token: string, id: string): Promise<void> {
  await fetch(`${BASE}/api/v1/notifications/${id}/read`, {
    method: 'PATCH', headers: authHeaders(token),
  })
}

export async function markAllNotificationsRead(token: string): Promise<void> {
  await fetch(`${BASE}/api/v1/notifications/read-all`, {
    method: 'POST', headers: authHeaders(token),
  })
}

export async function clearNotifications(token: string): Promise<void> {
  await fetch(`${BASE}/api/v1/notifications/clear`, {
    method: 'DELETE', headers: authHeaders(token),
  })
}

// ── Phase 6: Tax Report ───────────────────────────────────────────────────────

export type TaxTrade = {
  symbol: string
  signal: string
  entry_price: number
  exit_price: number
  quantity: number
  pnl: number
  holding_days: number
  category: 'STCG' | 'LTCG'
  opened_at: string | null
  closed_at: string | null
  mode: string
}

export type TaxSummarySection = {
  gain: number
  loss: number
  net: number
  tax_rate_pct: number
  estimated_tax: number
  exemption?: number
  taxable?: number
}

export type TaxReport = {
  fy: string
  mode: string
  total_trades: number
  summary: {
    stcg: TaxSummarySection
    ltcg: TaxSummarySection
    total_pnl: number
    estimated_total_tax: number
  }
  trades: TaxTrade[]
}

export async function getTaxReport(token: string, fy: string, mode: string): Promise<TaxReport> {
  const res = await fetch(
    `${BASE}/api/v1/tax/report?fy=${encodeURIComponent(fy)}&mode=${encodeURIComponent(mode)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export function exportTaxCsv(token: string, fy: string, mode: string): void {
  const url = `${BASE}/api/v1/tax/export?fy=${encodeURIComponent(fy)}&mode=${encodeURIComponent(mode)}`
  const a = document.createElement('a')
  a.href = url
  a.setAttribute('data-auth', token)
  // Download with auth header isn't directly possible; open in new tab
  // The endpoint falls back gracefully without auth (returns 401 which browser shows)
  // For simplicity, trigger via fetch + blob
  fetch(url, { headers: authHeaders(token) })
    .then(r => r.blob())
    .then(blob => {
      const href = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = href
      link.download = `mts_tax_${fy}_${mode}.csv`
      link.click()
      URL.revokeObjectURL(href)
    })
    .catch(() => {})
}

// ── Phase 7: Options Chain ────────────────────────────────────────────────────

export type OptionsRow = {
  strike: number
  last_price: number
  bid: number | null
  ask: number | null
  volume: number
  open_interest: number
  iv: number | null
  delta: number | null
  change_pct: number
  in_the_money: boolean
}

export type OptionsChain = {
  symbol: string
  expiry: string
  spot: number | null
  atm_strike: number | null
  pcr: number | null
  max_pain: number | null
  total_call_oi: number
  total_put_oi: number
  calls: OptionsRow[]
  puts: OptionsRow[]
}

export async function getOptionsExpiries(token: string, symbol: string): Promise<string[]> {
  const res = await fetch(
    `${BASE}/api/v1/options/${encodeURIComponent(symbol)}/expiries`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Failed to load expiries') }
  return res.json()
}

export async function getOptionsChain(token: string, symbol: string, expiry: string): Promise<OptionsChain> {
  const res = await fetch(
    `${BASE}/api/v1/options/${encodeURIComponent(symbol)}/chain?expiry=${encodeURIComponent(expiry)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Failed to load chain') }
  return res.json()
}

// ── Phase 7: Economic Calendar ────────────────────────────────────────────────

export type CalendarEvent = {
  id: string
  date: string
  title: string
  description: string
  type: string
  impact: string
  symbol?: string
}

export async function getCalendarEvents(token: string, fromDate: string, toDate: string): Promise<CalendarEvent[]> {
  const res = await fetch(
    `${BASE}/api/v1/calendar/events?from_date=${encodeURIComponent(fromDate)}&to_date=${encodeURIComponent(toDate)}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) return []
  return res.json()
}

// ── Phase 7: Custom Screener ──────────────────────────────────────────────────

export type ScreenerCriterion = {
  field: string
  operator: string
  value: number
}

export type ScreenerMeta = {
  fields: string[]
  operators: string[]
  universes: string[]
}

export type ScreenResult = {
  symbol: string
  name: string
  price: number
  change_pct: number
  rsi: number
  macd_hist: number
  sma20_ratio: number
  sma50_ratio: number
  volume_ratio: number
  atr_pct: number
  pe_ratio: number | null
  pb_ratio: number | null
  market_cap_cr: number | null
  dividend_yield: number | null
  roe: number | null
  debt_to_equity: number | null
  revenue_growth: number | null
}

export type SavedScreen = {
  id: string
  name: string
  universe: string
  criteria: ScreenerCriterion[]
  created_at: string
}

export async function getScreenerMeta(token: string): Promise<ScreenerMeta> {
  const res = await fetch(`${BASE}/api/v1/screener/meta`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function runScreen(
  token: string,
  body: { universe: string; criteria: ScreenerCriterion[]; limit?: number },
): Promise<{ total_scanned: number; matches: number; results: ScreenResult[] }> {
  const res = await fetch(`${BASE}/api/v1/screener/run`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Screen failed') }
  return res.json()
}

export async function listSavedScreens(token: string): Promise<SavedScreen[]> {
  const res = await fetch(`${BASE}/api/v1/screener/saved`, { headers: authHeaders(token) })
  if (!res.ok) return []
  return res.json()
}

export async function saveScreen(
  token: string,
  body: { name: string; universe: string; criteria: ScreenerCriterion[] },
): Promise<SavedScreen> {
  const res = await fetch(`${BASE}/api/v1/screener/saved`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Save failed') }
  return res.json()
}

export async function deleteSavedScreen(token: string, id: string): Promise<void> {
  await fetch(`${BASE}/api/v1/screener/saved/${id}`, { method: 'DELETE', headers: authHeaders(token) })
}

// ── Phase 6: Audit Log ────────────────────────────────────────────────────────

export type AuditEvent = {
  id: string
  user_id: string
  action: string
  resource: string
  details: Record<string, string>
  ip: string
  created_at: string
}

export type AuditPage = {
  total: number
  events: AuditEvent[]
}

export async function listAuditLog(
  token: string,
  params: { user_id?: string; action?: string; limit?: number; skip?: number } = {},
): Promise<AuditPage> {
  const q = new URLSearchParams()
  if (params.user_id) q.set('user_id', params.user_id)
  if (params.action) q.set('action', params.action)
  if (params.limit !== undefined) q.set('limit', String(params.limit))
  if (params.skip !== undefined) q.set('skip', String(params.skip))
  const res = await fetch(`${BASE}/api/v1/admin/audit?${q}`, { headers: authHeaders(token) })
  if (!res.ok) return { total: 0, events: [] }
  return res.json()
}

// ── Phase 8: Golden Stock — Intraday ─────────────────────────────────────────

export type BTSTCandidate = IntradayCandidate  // backward-compat alias
export type IntradayCandidate = {
  rank: number
  symbol: string
  name: string
  sector: string
  entry_price: number
  stop_loss: number
  target_1: number
  target_2: number
  risk_reward: number
  confidence_score: number
  fundamental_score: number
  technical_score: number
  momentum_score: number
  reasons: string[]
  current_price: number
  change_pct: number
  rsi: number
  adx: number
  volume_ratio: number
  macd_bullish: boolean
  near_day_high: boolean
  above_sma20: boolean
  above_sma50: boolean
  outcome?: string | null
  actual_close?: number | null
  actual_pct?: number | null
  resolved_at?: string | null
  ltp?: number | null
  pnl_amount?: number | null
  pnl_pct?: number | null
}

export type GoldenStockScan = {
  id?: string
  scan_date: string
  scan_time: string
  universe_scanned: number
  passed_filter: number
  picks: IntradayCandidate[]
  created_at?: string
}

export type GoldenStockHistoryItem = {
  id: string
  scan_date: string
  scan_time: string
  universe_scanned: number
  passed_filter: number
  pick_count: number
  top_symbol: string
  top_score: number
  top_entry_price?: number | null
  top_ltp?: number | null
  top_pnl_amount?: number | null
  top_pnl_pct?: number | null
  created_at?: string
}

export async function getGoldenStockLatest(token: string): Promise<GoldenStockScan> {
  const r = await fetch(`${BASE}/api/v1/golden-stock/latest`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getGoldenStockHistory(token: string, limit = 30): Promise<GoldenStockHistoryItem[]> {
  const r = await fetch(`${BASE}/api/v1/golden-stock/history?limit=${limit}`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getGoldenStockByDate(token: string, date: string): Promise<GoldenStockScan> {
  const r = await fetch(`${BASE}/api/v1/golden-stock/history/${date}`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function triggerGoldenStockScan(token: string): Promise<GoldenStockScan> {
  const r = await fetch(`${BASE}/api/v1/golden-stock/scan`, { method: 'POST', headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getGoldenStockPerformance(token: string): Promise<Record<string, unknown>> {
  const r = await fetch(`${BASE}/api/v1/golden-stock/performance`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

// ── Golden Egg (single-pick daily email + history + predictions) ────────────

export type GoldenEggSizing = {
  qty: number
  position_value: number
  expected_profit: number
  max_loss: number
  capped: boolean
}

export type GoldenEggPick = {
  id: string
  scan_date: string
  pick: IntradayCandidate | null
  sizing: GoldenEggSizing | null
  target_profit: number
  market_context: string | null
  created_at?: string
  updated_at?: string
}

export type GoldenEggHistoryItem = GoldenEggPick

export type GoldenEggPredictionPoint = {
  time: number
  predicted_close: number
  upper: number
  lower: number
  actual_close?: number | null
  hit?: boolean | null
}

export type GoldenEggPrediction = {
  symbol: string
  period: string
  candles: HistoryBar[]
  generated_at?: string
  last_actual_time?: number
  last_actual_close?: number
  predicted: GoldenEggPredictionPoint[]
  history: GoldenEggPredictionPoint[]
  accuracy: { sample_size: number; hit_rate_pct?: number; avg_error_pct?: number }
  day_high?: number | null
  day_low?: number | null
  week_high?: number | null
  week_low?: number | null
  month_high?: number | null
  month_low?: number | null
  method: string
  note?: string
}

export async function getGoldenEggToday(token: string): Promise<GoldenEggPick> {
  const r = await fetch(`${BASE}/api/v1/golden-egg/today`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getGoldenEggById(token: string, id: string): Promise<GoldenEggPick> {
  const r = await fetch(`${BASE}/api/v1/golden-egg/pick/${encodeURIComponent(id)}`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getGoldenEggHistory(token: string, limit = 30): Promise<GoldenEggHistoryItem[]> {
  const r = await fetch(`${BASE}/api/v1/golden-egg/history?limit=${limit}`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function triggerGoldenEggScan(token: string): Promise<{ pick: IntradayCandidate | null; message?: string }> {
  const r = await fetch(`${BASE}/api/v1/golden-egg/scan`, { method: 'POST', headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getGoldenEggPrediction(token: string, period: string, id?: string): Promise<GoldenEggPrediction> {
  const q = new URLSearchParams({ period })
  if (id) q.set('id', id)
  const r = await fetch(`${BASE}/api/v1/golden-egg/predict?${q}`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

// ── Stock Analysis (search any symbol -- chart + AI signal + forecast) ──────

export async function getStockAnalysisPrediction(token: string, symbol: string, period: string): Promise<GoldenEggPrediction> {
  const q = new URLSearchParams({ symbol, period })
  const r = await fetch(`${BASE}/api/v1/stock-analysis/predict?${q}`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

// ── Watchlist History (SotD / BTST / Golden Stock pick tracking) ────────────

export type WatchlistHistorySource = 'SOTD' | 'BTST' | 'GOLDEN_STOCK' | 'GOLDEN_EGG'

export type WatchlistHistorySnapshot = {
  date: string
  trading_day_number: number
  price: number
  pnl_pct: number
  captured_at: string
}

export type WatchlistHistoryPick = {
  id: string
  source: WatchlistHistorySource
  symbol: string
  name: string
  sector: string
  announced_date: string
  announced_at: string
  buy_price: number
  stop_loss: number | null
  target: number | null
  source_score: number | null
  window_days: number
  trading_day_count: number
  frozen: boolean
  frozen_at: string | null
  last_price: number | null
  last_pnl_pct: number | null
  last_snapshot_date: string | null
  snapshots: WatchlistHistorySnapshot[]
}

export async function getWatchlistHistoryPicks(
  token: string,
  params: { source?: string; active?: boolean; start_date?: string; end_date?: string; limit?: number } = {},
): Promise<WatchlistHistoryPick[]> {
  const q = new URLSearchParams()
  if (params.source) q.set('source', params.source)
  if (params.active !== undefined) q.set('active', String(params.active))
  if (params.start_date) q.set('start_date', params.start_date)
  if (params.end_date) q.set('end_date', params.end_date)
  q.set('limit', String(params.limit ?? 200))
  const res = await fetch(`${BASE}/api/v1/watchlist-history/picks?${q}`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

// ── DSWS (Daily Discovery Watchlist Summary) ─────────────────────────────────

export type DswsBucket = 'STRONG_BUY' | 'BUY' | 'SELL' | 'STRONG_SELL'

export type DswsCheckpoint = {
  time: string
  price: number
  pct_change: number
  captured_at: string
}

export type DswsPick = {
  symbol: string
  name: string
  signal: DswsBucket
  score: number
  entry_price: number
  stop_loss: number
  target: number
  added_at: string
  checkpoints: DswsCheckpoint[]
  close_price?: number | null
  close_pct?: number | null
}

export type DswsScan = {
  id?: string
  scan_date: string
  generated_at: string
  closed_out: boolean
  buckets: Record<DswsBucket, DswsPick[]>
}

export type DswsReportEntry = {
  symbol: string
  name: string
  scan_date: string
  pct_change: number
  selected_at: string
  entry_price: number | null
  current_price: number | null
  forecast: 'UP' | 'DOWN' | 'FLAT' | 'N/A'
  ai_score: number
}

export type DswsBucketStats = {
  count: number
  avg_return_pct: number
  win_rate_pct: number
  best: DswsReportEntry | null
  worst: DswsReportEntry | null
  entries: DswsReportEntry[]
}

export type DswsEngine = 'STOCK_OF_DAY' | 'GOLDEN_STOCK' | 'BTST'

export type DswsReport = {
  period: 'day' | 'week' | 'month'
  start_date: string
  end_date: string
  days_included: number
  buckets: Record<DswsBucket, DswsBucketStats>
  engines: Record<DswsEngine, DswsBucketStats>
  best_stock: DswsReportEntry | null
  worst_stock: DswsReportEntry | null
}

export async function getDswsToday(token: string): Promise<DswsScan> {
  const r = await fetch(`${BASE}/api/v1/dsws/today`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getDswsByDate(token: string, date: string): Promise<DswsScan> {
  const r = await fetch(`${BASE}/api/v1/dsws/history/${date}`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getDswsReport(
  token: string,
  period: 'day' | 'week' | 'month',
  date?: string,
): Promise<DswsReport> {
  const q = date ? `period=${period}&date=${date}` : `period=${period}`
  const r = await fetch(`${BASE}/api/v1/dsws/report?${q}`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function triggerDswsGenerate(token: string): Promise<DswsScan> {
  const r = await fetch(`${BASE}/api/v1/dsws/generate`, { method: 'POST', headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function triggerDswsTrack(token: string): Promise<{ recorded: number }> {
  const r = await fetch(`${BASE}/api/v1/dsws/track`, { method: 'POST', headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

// ── BTST (Buy Today, Sell Tomorrow) ──────────────────────────────────────────

export type BTSTPick = {
  rank: number
  symbol: string
  name: string
  sector: string
  entry_price: number
  stop_loss: number
  target_1: number
  target_2: number
  risk_reward: number
  confidence_score: number
  breakout_score: number
  relative_strength_score: number
  volume_score: number
  news_score: number
  fo_score: number
  reasons: string[]
  current_price: number
  change_pct: number
  rsi: number
  volume_ratio: number
  breakout_consolidation: boolean
  consolidation_days: number
  relative_strength_5d: number
  relative_strength_20d: number
  news_sentiment: number | null
  news_mentions: number
  pcr: number | null
  fo_bullish: boolean
  above_sma20: boolean
  above_sma50: boolean
  outcome?: string | null
  actual_close?: number | null
  actual_pct?: number | null
  resolved_at?: string | null
  ltp?: number | null
  pnl_amount?: number | null
  pnl_pct?: number | null
}

export type BTSTScanResult = {
  id?: string
  scan_date: string
  scan_time: string
  universe_scanned: number
  passed_filter: number
  nifty_ret_5d: number
  nifty_ret_20d: number
  picks: BTSTPick[]
  created_at?: string
}

export type BTSTHistoryItem = {
  id: string
  scan_date: string
  scan_time: string
  universe_scanned: number
  passed_filter: number
  pick_count: number
  top_symbol: string
  top_score: number
  top_entry_price?: number | null
  top_ltp?: number | null
  top_pnl_amount?: number | null
  top_pnl_pct?: number | null
  created_at?: string
}

export async function getBTSTLatest(token: string): Promise<BTSTScanResult> {
  const r = await fetch(`${BASE}/api/v1/btst/latest`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getBTSTHistory(token: string, limit = 30): Promise<BTSTHistoryItem[]> {
  const r = await fetch(`${BASE}/api/v1/btst/history?limit=${limit}`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getBTSTByDate(token: string, date: string): Promise<BTSTScanResult> {
  const r = await fetch(`${BASE}/api/v1/btst/history/${date}`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function triggerBTSTScan(token: string): Promise<BTSTScanResult> {
  const r = await fetch(`${BASE}/api/v1/btst/scan`, { method: 'POST', headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getBTSTPerformance(token: string): Promise<Record<string, unknown>> {
  const r = await fetch(`${BASE}/api/v1/btst/performance`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

// ── Kotegawa Reversal (BNF-style mean reversion) ─────────────────────────────

export type KotegawaPick = {
  rank: number
  symbol: string
  name: string
  sector: string
  entry_price: number
  stop_loss: number
  target_1: number
  target_2: number
  risk_reward: number
  confidence_score: number
  capitulation_score: number
  volume_score: number
  kairi_score: number
  reversal_score: number
  reasons: string[]
  current_price: number
  change_pct: number
  decline_1d_pct: number
  decline_3d_pct: number
  rsi: number
  volume_ratio: number
  kairi_pct: number
  sma25: number
  avg_daily_value_cr: number
  closed_upper_half: boolean
  hammer_candle: boolean
  relative_weakness_pct: number
  outcome?: string | null
  actual_close?: number | null
  actual_pct?: number | null
  resolved_at?: string | null
  ltp?: number | null
  pnl_amount?: number | null
  pnl_pct?: number | null
}

export type KotegawaScanResult = {
  id?: string
  scan_date: string
  scan_time: string
  universe_scanned: number
  passed_filter: number
  nifty_change_pct: number
  picks: KotegawaPick[]
  created_at?: string
}

export type KotegawaHistoryItem = {
  id: string
  scan_date: string
  scan_time: string
  universe_scanned: number
  passed_filter: number
  pick_count: number
  top_symbol: string
  top_score: number
  top_entry_price?: number | null
  top_ltp?: number | null
  top_pnl_amount?: number | null
  top_pnl_pct?: number | null
  created_at?: string
}

export async function getKotegawaLatest(token: string): Promise<KotegawaScanResult> {
  const r = await fetch(`${BASE}/api/v1/kotegawa/latest`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getKotegawaHistory(token: string, limit = 30): Promise<KotegawaHistoryItem[]> {
  const r = await fetch(`${BASE}/api/v1/kotegawa/history?limit=${limit}`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getKotegawaByDate(token: string, date: string): Promise<KotegawaScanResult> {
  const r = await fetch(`${BASE}/api/v1/kotegawa/history/${date}`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function triggerKotegawaScan(token: string): Promise<KotegawaScanResult> {
  const r = await fetch(`${BASE}/api/v1/kotegawa/scan`, { method: 'POST', headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getKotegawaPerformance(token: string): Promise<Record<string, unknown>> {
  const r = await fetch(`${BASE}/api/v1/kotegawa/performance`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

// ── Kotegawa Early Reversal / Kotegawa Intraday ──────────────────────────────
// Same underlying candidate shape as Kotegawa Reversal (KotegawaPick/
// KotegawaScanResult/KotegawaHistoryItem) -- these two variants only differ
// in scan cadence/universe/threshold and same-day (WIN/LOSS/NEUTRAL,
// Golden-Egg-style) vs multi-day resolution on the backend, not in the pick
// shape itself. Reusing the same types lets the frontend's
// KotegawaStrategyPanel render all three from one component.

export async function getKotegawaEarlyLatest(token: string): Promise<KotegawaScanResult> {
  const r = await fetch(`${BASE}/api/v1/kotegawa-early/latest`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getKotegawaEarlyHistory(token: string, limit = 30): Promise<KotegawaHistoryItem[]> {
  const r = await fetch(`${BASE}/api/v1/kotegawa-early/history?limit=${limit}`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getKotegawaEarlyByDate(token: string, date: string): Promise<KotegawaScanResult> {
  const r = await fetch(`${BASE}/api/v1/kotegawa-early/history/${date}`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function triggerKotegawaEarlyScan(token: string): Promise<KotegawaScanResult> {
  const r = await fetch(`${BASE}/api/v1/kotegawa-early/scan`, { method: 'POST', headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getKotegawaEarlyPerformance(token: string): Promise<Record<string, unknown>> {
  const r = await fetch(`${BASE}/api/v1/kotegawa-early/performance`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getKotegawaIntradayLatest(token: string): Promise<KotegawaScanResult> {
  const r = await fetch(`${BASE}/api/v1/kotegawa-intraday/latest`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getKotegawaIntradayHistory(token: string, limit = 30): Promise<KotegawaHistoryItem[]> {
  const r = await fetch(`${BASE}/api/v1/kotegawa-intraday/history?limit=${limit}`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getKotegawaIntradayByDate(token: string, date: string): Promise<KotegawaScanResult> {
  const r = await fetch(`${BASE}/api/v1/kotegawa-intraday/history/${date}`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function triggerKotegawaIntradayScan(token: string): Promise<KotegawaScanResult> {
  const r = await fetch(`${BASE}/api/v1/kotegawa-intraday/scan`, { method: 'POST', headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getKotegawaIntradayPerformance(token: string): Promise<Record<string, unknown>> {
  const r = await fetch(`${BASE}/api/v1/kotegawa-intraday/performance`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

// ── Market Sentiment Forecast ────────────────────────────────────────────────

export type SentimentForecastDay = {
  date: string
  weekday: string
  forecast_bull_pct: number
  forecast_label: string
  actual_bull_pct: number | null
  actual_label: string | null
  label_match: boolean | null
  error_pct: number | null
  resolved_at: string | null
}

export type SentimentForecastAccuracy = {
  days_resolved: number
  days_correct: number
  accuracy_pct: number | null
  avg_error_pct: number | null
}

export type SentimentForecastInputs = {
  avg_bull_pct_3d: number
  days_of_history_used: number
  vix_value: number | null
  vix_adjustment: number
  nifty_momentum_pct: number
  nifty_adjustment: number
}

export type WeeklySentimentForecast = {
  week_start: string
  generated_at: string
  inputs: SentimentForecastInputs
  days: SentimentForecastDay[]
  accuracy: SentimentForecastAccuracy
}

export async function getCurrentWeekSentimentForecast(token: string): Promise<WeeklySentimentForecast | null> {
  const r = await fetch(`${BASE}/api/v1/sentiment-forecast/current-week`, { headers: authHeaders(token) })
  if (r.status === 404) return null
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getSentimentForecastWeek(token: string, weekStart: string): Promise<WeeklySentimentForecast | null> {
  const r = await fetch(`${BASE}/api/v1/sentiment-forecast/week/${weekStart}`, { headers: authHeaders(token) })
  if (r.status === 404) return null
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getSentimentForecastHistory(token: string, limit = 12): Promise<WeeklySentimentForecast[]> {
  const r = await fetch(`${BASE}/api/v1/sentiment-forecast/history?limit=${limit}`, { headers: authHeaders(token) })
  if (!r.ok) return []
  return r.json()
}

export async function getLastWeekSentimentForecast(token: string): Promise<WeeklySentimentForecast | null> {
  const r = await fetch(`${BASE}/api/v1/sentiment-forecast/last-week`, { headers: authHeaders(token) })
  if (r.status === 404) return null
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

// Rolls up every week whose Monday falls in the given calendar month --
// there's no separate "monthly forecast" generated (the forecast itself is
// only ever week-ahead), this pools already-generated weekly forecasts and
// their resolved actuals into one accuracy plus a per-week breakdown.
export type MonthlySentimentRollup = {
  year: number
  month: number
  month_start: string
  month_end: string
  weeks: WeeklySentimentForecast[]
  accuracy: SentimentForecastAccuracy
}

export async function getLastMonthSentimentForecast(token: string): Promise<MonthlySentimentRollup> {
  const r = await fetch(`${BASE}/api/v1/sentiment-forecast/last-month`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function getMonthSentimentForecast(token: string, year: number, month: number): Promise<MonthlySentimentRollup> {
  const r = await fetch(`${BASE}/api/v1/sentiment-forecast/month/${year}/${month}`, { headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function generateSentimentForecast(token: string): Promise<WeeklySentimentForecast> {
  const r = await fetch(`${BASE}/api/v1/sentiment-forecast/generate`, { method: 'POST', headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

export async function triggerSentimentSnapshot(token: string): Promise<Record<string, unknown>> {
  const r = await fetch(`${BASE}/api/v1/sentiment-forecast/snapshot`, { method: 'POST', headers: authHeaders(token) })
  if (!r.ok) throw new Error(await r.text())
  return r.json()
}

// ── Chat Trading Agent ───────────────────────────────────────────────────────

export type TradingAgentLink = { href: string; label: string }
export type TradingAgentReply = { answer: string; suggestions: string[]; link?: TradingAgentLink | null }

export async function askTradingAgent(token: string, question: string): Promise<TradingAgentReply> {
  const res = await fetch(`${BASE}/api/v1/agent/chat`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify({ question }),
  })
  if (!res.ok) throw new Error('Trading agent is unavailable right now')
  return res.json()
}

// ── Historical Data (via connected Zerodha broker session) ──────────────────

export type HistoricalDataInterval =
  'minute' | '3minute' | '5minute' | '10minute' | '15minute' | '30minute' | '60minute' | 'day'

export type HistoricalDownloadResult = {
  symbol: string
  ok: boolean
  error: string | null
  candles_saved: number
}

export type HistoricalCandle = {
  time: string
  open: number
  high: number
  low: number
  close: number
  volume: number
  open_interest: number | null
}

export type HistoricalDownloadedSeries = {
  symbol: string
  exchange: string
  interval: string
  candles: number
  from_time: string
  to_time: string
  friendly_label: string | null
}

export async function downloadHistoricalData(token: string, body: {
  symbols: string[]
  exchange: string
  interval: HistoricalDataInterval
  from_date: string
  to_date: string
  include_oi: boolean
}): Promise<{ results: HistoricalDownloadResult[] }> {
  const res = await fetch(`${BASE}/api/v1/historical-data/download`, {
    method: 'POST',
    headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Download failed') }
  return res.json()
}

export async function getHistoricalCandles(token: string, params: {
  symbol: string
  exchange: string
  interval: HistoricalDataInterval
  from_date: string
  to_date: string
}): Promise<HistoricalCandle[]> {
  const q = new URLSearchParams(params)
  const res = await fetch(`${BASE}/api/v1/historical-data/candles?${q}`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch candles')
  return res.json()
}

export async function listDownloadedHistoricalSymbols(token: string): Promise<HistoricalDownloadedSeries[]> {
  const res = await fetch(`${BASE}/api/v1/historical-data/symbols`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch downloaded symbols')
  return res.json()
}

export async function deleteHistoricalSeries(token: string, params: {
  symbol: string
  exchange: string
  interval: string
}): Promise<{ deleted: number }> {
  const q = new URLSearchParams(params)
  const res = await fetch(`${BASE}/api/v1/historical-data/symbols?${q}`, {
    method: 'DELETE', headers: authHeaders(token),
  })
  if (!res.ok) throw new Error('Failed to delete series')
  return res.json()
}

export type McxContractOption = { value: string; label: string }

export async function listMcxContracts(token: string): Promise<McxContractOption[]> {
  const res = await fetch(`${BASE}/api/v1/historical-data/mcx-contracts`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch MCX contracts')
  return res.json()
}

// ── AI Strategy Lab ───────────────────────────────────────────────────────────

export type StrategyCandidate = {
  id: string
  name: string
  family: string
  description: string
  params: Record<string, number>
  stop_loss_pct: number
  target_pct: number
  trailing_stop_pct: number | null
  position_size_pct: number
}

export type BacktestMetrics = {
  total_trades: number
  win_rate_pct: number
  profit_factor: number
  expectancy: number
  cagr_pct: number
  sharpe_ratio: number
  sortino_ratio: number
  max_drawdown_pct: number
  avg_holding_hours: number
  net_pnl: number
  final_equity: number
  recovery_factor: number
  // Optional -- absent on results computed before this field existed (see
  // BacktestMetrics's own backward-compat defaulting in strategy_lab.py).
  long_trades?: number
  short_trades?: number
  long_win_rate_pct?: number
  short_win_rate_pct?: number
  // Entry signals that fired but couldn't be sized (capital too small for
  // this instrument's price at the candidate's risk%/stop distance) -- a
  // nonzero value alongside total_trades=0 means "capital too small", not
  // "no setups found". See engine.py's capped_quantity.
  signals_skipped_for_sizing?: number
}

export type WalkForwardSplit = {
  train_metrics: BacktestMetrics
  test_metrics: BacktestMetrics
  stability_score: number
}

export type StrategyLabResultSummary = {
  id: string
  candidate: StrategyCandidate
  full_metrics: BacktestMetrics
  walk_forward: { stability_score: number }
  composite_score: number
}

// Top-N completed backtest runs for one instrument, across every strategy
// family/version ever tried -- "which strategy is actually best for this
// symbol" (see backend strategy_lab_service.get_symbol_comparison).
export type SymbolComparisonRow = {
  run_id: string
  created_at: string
  candidate_name: string | null
  family: string | null
  composite_score: number
  metrics: BacktestMetrics | null
}
export type SymbolComparison = {
  symbol: string
  total_completed_runs: number
  rows: SymbolComparisonRow[]
}

export async function getSymbolComparison(token: string, symbol: string, limit = 10): Promise<SymbolComparison> {
  const res = await fetch(
    `${BASE}/api/v1/strategy-lab/compare/${encodeURIComponent(symbol)}?limit=${limit}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to fetch symbol comparison')
  }
  return res.json()
}

export type StrategyLabTrade = {
  entry_time: string
  exit_time: string
  signal: string
  entry_price: number
  exit_price: number
  quantity: number
  pnl: number
  pnl_pct: number
  exit_reason: string
}

// Backtests one of the five live scanning strategies (Golden Stock, BTST,
// Stock of the Day, Chartink Breakout Watchlist, Golden Egg) against its
// own real historical picks -- not a synthetic re-simulation, see backend
// strategy_lab_live_backtest_service.py's module docstring.
export type LiveBacktestSource =
  | 'golden_stock'
  | 'btst'
  | 'stock_of_day'
  | 'chartink'
  | 'golden_egg'
  | 'kotegawa'
  | 'kotegawa_early'
  | 'kotegawa_intraday'

export type LiveStrategyBacktestResult = {
  source: LiveBacktestSource
  label: string
  full_metrics: BacktestMetrics
  equity_curve: { time: string; equity: number }[]
  drawdown_curve: { time: string; drawdown_pct: number }[]
  trades: StrategyLabTrade[]
  total_trades: number
  total_picks_before_gates: number
}

export async function getLiveStrategyBacktest(token: string, params: {
  source: LiveBacktestSource
  from_date?: string
  to_date?: string
  capital?: number
  // Quality gates -- only meaningful for Golden Stock/BTST, which score
  // each pick with confidence/RSI/volume-ratio (Golden Stock also has ADX;
  // BTST doesn't track it, see backend's own _passes_gates()).
  min_confidence?: number
  max_rsi?: number
  min_volume_ratio?: number
  min_adx?: number
}): Promise<LiveStrategyBacktestResult> {
  const q = new URLSearchParams({ source: params.source, capital: String(params.capital ?? 100_000) })
  if (params.from_date) q.set('from_date', params.from_date)
  if (params.to_date) q.set('to_date', params.to_date)
  if (params.min_confidence !== undefined) q.set('min_confidence', String(params.min_confidence))
  if (params.max_rsi !== undefined) q.set('max_rsi', String(params.max_rsi))
  if (params.min_volume_ratio !== undefined) q.set('min_volume_ratio', String(params.min_volume_ratio))
  if (params.min_adx !== undefined) q.set('min_adx', String(params.min_adx))
  const res = await fetch(`${BASE}/api/v1/strategy-lab/live-backtest?${q}`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to run backtest')
  }
  return res.json()
}

export type KotegawaBacktestVariant = 'reversal' | 'early' | 'intraday'

// Walk-forward historical re-simulation of one Kotegawa variant's rule set
// against real past OHLCV -- a genuine trade sample right now, unlike
// getLiveStrategyBacktest's kotegawa/kotegawa_early/kotegawa_intraday
// sources which only have real picks once the live scans accumulate them
// over time. Same response shape, so it reuses all the same rendering.
// Not instant -- expect several minutes for the NIFTY_500-scoped variants
// (reversal/early).
export async function getKotegawaHistoricalBacktest(token: string, params: {
  variant: KotegawaBacktestVariant
  from_date: string
  to_date: string
  capital?: number
}): Promise<LiveStrategyBacktestResult> {
  const q = new URLSearchParams({
    variant: params.variant,
    from_date: params.from_date,
    to_date: params.to_date,
    capital: String(params.capital ?? 100_000),
  })
  const res = await fetch(`${BASE}/api/v1/kotegawa/backtest-historical?${q}`, { headers: authHeaders(token) })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new Error((b as { detail?: string }).detail ?? 'Failed to run historical backtest')
  }
  return res.json()
}

export type StrategyLabResultDetail = {
  id: string
  run_id: string
  candidate: StrategyCandidate
  full_metrics: BacktestMetrics
  walk_forward: WalkForwardSplit
  composite_score: number
  equity_curve: { time: string; equity: number }[]
  drawdown_curve: { time: string; drawdown_pct: number }[]
  trades: StrategyLabTrade[]
}

export type StrategyLabRun = {
  id: string
  user_id: string
  symbol: string
  exchange: string
  interval: string
  from_date: string
  to_date: string
  capital: number
  status: 'pending' | 'downloading' | 'generating' | 'running' | 'completed' | 'failed'
  total_candidates: number
  completed_candidates: number
  error: string | null
  created_at: string
  completed_at: string | null
  // This run's own top-scoring result once it completes -- lets Past Runs
  // show "which strategy was best for this symbol" without a separate
  // results fetch per row. Null until the run finishes.
  best_candidate_name: string | null
  best_composite_score: number | null
}

export async function startStrategyLabRun(token: string, body: {
  symbol: string
  exchange: string
  interval: HistoricalDataInterval
  from_date: string
  to_date: string
  capital: number
}): Promise<{ run_id: string }> {
  const res = await fetch(`${BASE}/api/v1/strategy-lab/runs`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Failed to start run') }
  return res.json()
}

export async function startTrendPullbackRun(token: string, body: {
  symbol: string
  exchange: string
  from_date: string
  to_date: string
  capital: number
  version: 'v1.0' | 'v2.0'
}): Promise<{ run_id: string }> {
  const res = await fetch(`${BASE}/api/v1/strategy-lab/runs/trend-pullback`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Failed to start run') }
  return res.json()
}

export async function startOrbRun(token: string, body: {
  symbol: string
  exchange: string
  interval: HistoricalDataInterval
  from_date: string
  to_date: string
  capital: number
}): Promise<{ run_id: string }> {
  const res = await fetch(`${BASE}/api/v1/strategy-lab/runs/opening-range-breakout`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Failed to start run') }
  return res.json()
}

// ── Index Scan -- runs the full generated sweep across every symbol in an
// index universe (currently just NIFTY50), one full StrategyLabRun per
// symbol, then ranks symbols by their own best composite_score. ───────────

export type IndexScanRun = {
  id: string
  user_id: string
  index: string
  exchange: string
  interval: string
  from_date: string
  to_date: string
  capital: number
  status: 'pending' | 'running' | 'completed' | 'failed'
  total_symbols: number
  completed_symbols: number
  child_run_ids: Record<string, string>
  failed_symbols: string[]
  error: string | null
  created_at: string
  completed_at: string | null
}

export type IndexScanRankingRow = StrategyLabResultSummary & { symbol: string; run_id: string }

// No `exchange` here -- the backend derives it from `index` itself (each
// index universe has exactly one correct exchange), so there's no way to
// request e.g. NIFTY50 against the wrong exchange from this client either.
export async function startIndexScanRun(token: string, body: {
  index: string
  interval: HistoricalDataInterval
  from_date: string
  to_date: string
  capital: number
}): Promise<{ scan_id: string }> {
  const res = await fetch(`${BASE}/api/v1/strategy-lab/index-scan`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Failed to start index scan') }
  return res.json()
}

export type IndexUniverseOption = { index: string; exchange: string; symbol_count: number }

export async function listIndexUniverses(token: string): Promise<IndexUniverseOption[]> {
  const res = await fetch(`${BASE}/api/v1/strategy-lab/index-scan/universes`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch index universes')
  return res.json()
}

export async function listIndexScans(token: string): Promise<IndexScanRun[]> {
  const res = await fetch(`${BASE}/api/v1/strategy-lab/index-scan`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch index scans')
  return res.json()
}

export async function getIndexScan(token: string, scanId: string): Promise<IndexScanRun> {
  const res = await fetch(`${BASE}/api/v1/strategy-lab/index-scan/${scanId}`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch index scan')
  return res.json()
}

export async function getIndexScanRanking(token: string, scanId: string): Promise<IndexScanRankingRow[]> {
  const res = await fetch(`${BASE}/api/v1/strategy-lab/index-scan/${scanId}/ranking`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch index scan ranking')
  return res.json()
}

// ── Symbol Sweep -- the inverse of Index Scan: runs every strategy
// family/version (ORB, both Trend Pullback versions, every RSI Reversion
// version, the generated sweep) against one symbol, one full StrategyLabRun
// per strategy, then the existing getSymbolComparison ranks them all since
// each step is an ordinary StrategyLabRun. ─────────────────────────────────

export type SymbolSweepRun = {
  id: string
  user_id: string
  symbol: string
  exchange: string
  interval: string
  from_date: string
  to_date: string
  capital: number
  status: 'pending' | 'running' | 'completed' | 'failed'
  total_strategies: number
  completed_strategies: number
  child_run_ids: Record<string, string>
  failed_strategies: string[]
  error: string | null
  created_at: string
  completed_at: string | null
}

export async function startSymbolSweepRun(token: string, body: {
  symbol: string
  exchange: string
  interval: HistoricalDataInterval
  from_date: string
  to_date: string
  capital: number
}): Promise<{ sweep_id: string }> {
  const res = await fetch(`${BASE}/api/v1/strategy-lab/symbol-sweep`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Failed to start symbol sweep') }
  return res.json()
}

export async function listSymbolSweeps(token: string): Promise<SymbolSweepRun[]> {
  const res = await fetch(`${BASE}/api/v1/strategy-lab/symbol-sweep`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch symbol sweeps')
  return res.json()
}

export async function getSymbolSweep(token: string, sweepId: string): Promise<SymbolSweepRun> {
  const res = await fetch(`${BASE}/api/v1/strategy-lab/symbol-sweep/${sweepId}`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch symbol sweep')
  return res.json()
}

export async function startRsiReversionRun(token: string, body: {
  symbol: string
  exchange: string
  from_date: string
  to_date: string
  capital: number
  version: 'v1.0' | 'v2.0' | 'v2.1' | 'v2.2' | 'v3.0' | 'v4.0'
}): Promise<{ run_id: string }> {
  const res = await fetch(`${BASE}/api/v1/strategy-lab/runs/rsi-reversion`, {
    method: 'POST', headers: { ...authHeaders(token), 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Failed to start run') }
  return res.json()
}

// Paginated -- an Index Scan alone creates one run per symbol (50 for
// NIFTY 50), so the old flat unpaginated list silently hid everything past
// the 20 most recent runs. `total` lets the caller show/hide "Load more".
export type RunSortBy = 'created_at' | 'score' | 'symbol' | 'status'

export async function listStrategyLabRuns(
  token: string, limit = 20, offset = 0, sortBy: RunSortBy = 'created_at', sortDir: 1 | -1 = -1,
): Promise<{ runs: StrategyLabRun[]; total: number }> {
  const res = await fetch(
    `${BASE}/api/v1/strategy-lab/runs?limit=${limit}&offset=${offset}&sort_by=${sortBy}&sort_dir=${sortDir}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) throw new Error('Failed to fetch runs')
  return res.json()
}

export async function getStrategyLabRun(token: string, runId: string): Promise<StrategyLabRun> {
  const res = await fetch(`${BASE}/api/v1/strategy-lab/runs/${runId}`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch run')
  return res.json()
}

export async function listStrategyLabResults(token: string, runId: string): Promise<StrategyLabResultSummary[]> {
  const res = await fetch(`${BASE}/api/v1/strategy-lab/runs/${runId}/results`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch results')
  return res.json()
}

export async function getStrategyLabResult(token: string, runId: string, resultId: string): Promise<StrategyLabResultDetail> {
  const res = await fetch(`${BASE}/api/v1/strategy-lab/runs/${runId}/results/${resultId}`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch result detail')
  return res.json()
}

// Bootstrap-resamples a result's own trade returns thousands of times to
// build a distribution of possible outcomes -- works for any completed
// backtest result (Generate & Backtest, Trend Pullback, ORB, RSI Reversion,
// an Index Scan symbol's result), not just RSI.
export type MonteCarloResult = {
  num_simulations: number
  trades_per_simulation: number
  starting_capital: number
  final_equity_p5: number
  final_equity_p25: number
  final_equity_p50: number
  final_equity_p75: number
  final_equity_p95: number
  max_drawdown_pct_p50: number
  max_drawdown_pct_p95: number
  net_pnl_pct_p5: number
  net_pnl_pct_p50: number
  net_pnl_pct_p95: number
  probability_of_loss_pct: number
  probability_of_ruin_pct: number
}

export async function getResultMonteCarlo(
  token: string, runId: string, resultId: string, simulations = 2000,
): Promise<MonteCarloResult> {
  const res = await fetch(
    `${BASE}/api/v1/strategy-lab/runs/${runId}/results/${resultId}/monte-carlo?simulations=${simulations}`,
    { headers: authHeaders(token) },
  )
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Failed to run Monte Carlo simulation') }
  return res.json()
}

// ── Performance dashboard (cross-engine win/loss) ───────────────────────────

// tracked=false (Chartink, Golden Egg) means the source has no resolved
// win/loss outcome data yet -- score entry/SL/target once and never check
// what happened afterward -- so every field but total_calls is null rather
// than a fabricated number. See performance_dashboard_service.py.
export type PerformanceSource = {
  key: string
  label: string
  tracked: boolean
  total_calls: number
  resolved: number | null
  open: number | null
  wins: number | null
  losses: number | null
  other: number | null
  win_rate_pct: number | null
  avg_return_pct: number | null
}

export type PerformanceSummary = {
  days: number | null
  as_of: string
  sources: PerformanceSource[]
  overall: {
    total_calls: number
    tracked_sources: number
    untracked_sources: number
    wins: number
    losses: number
    win_rate_pct: number | null
  }
}

export async function getPerformanceSummary(token: string, days: number | null = 90): Promise<PerformanceSummary> {
  const params = days != null ? `?days=${days}` : ''
  const res = await fetch(`${BASE}/api/v1/performance/summary${params}`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch performance summary')
  return res.json()
}

// Click-through detail behind one source's win/loss count on the summary.
export type PerformanceCall = {
  symbol: string
  date: string | null
  entry_price: number | null
  exit_price: number | null
  return_pct: number | null
  outcome_label: string
}

export async function getPerformanceCalls(
  token: string, source: string, outcome: 'win' | 'loss' | 'open', days: number | null = 90,
): Promise<PerformanceCall[]> {
  const params = new URLSearchParams({ source, outcome })
  if (days != null) params.set('days', String(days))
  const res = await fetch(`${BASE}/api/v1/performance/calls?${params}`, { headers: authHeaders(token) })
  if (!res.ok) throw new Error('Failed to fetch calls')
  return res.json()
}

// ── NSE MCP dashboard (NSE's hosted MCP servers, proxied by the backend) ──────

export type NseRule = { label: string; passed: boolean }

export type NseTradeIdea = {
  horizon: string
  symbol: string
  signal: 'BUY' | 'SELL' | 'HOLD'
  confidence: number
  entry_price: number | null
  stop_loss: number | null
  target: number | null
  risk_reward_ratio: number | null
  holding_period: string
  explanation: string
  rules: NseRule[]
  pass_ratio: number
}

export type NseMover = {
  symbol: string
  ltp: number | null
  pct_change: number | null
  volume: number | null
  traded_value: number | null
}

export type NseHorizonMeta = { key: string; label: string; side: 'BUY' | 'SELL'; holding_period: string }

export type NseMarket = {
  as_of: string | null
  benchmarks: Record<string, { close: number; change_pct: number }>
  live_benchmark: { name: string; last: number; change: number; percChange: number } | null
  key_benchmarks: { name: string; last: number; change: number; percChange: number }[]
  wrap_time: string | null
  index_breadth: { up: number; down: number; unchanged: number; reading: string } | null
  stock_breadth: { up: number; down: number; unchanged: number; up_pct: number; reading: string; stocks: number } | null
  india_vix: { level: number | null; change_1d_pct: number | null; direction_1w: string | null; percentile_1y: number | null }
  breadth_reading: string | null
  valuation_nifty50: { pe: number | null; pe_percentile_2y: number | null; pb: number | null; div_yield_pct: number | null }
}

export type NseDashboard = {
  generated_at: string
  trade_date: string
  disclaimer: string
  market: NseMarket
  movers: { gainers: NseMover[]; losers: NseMover[]; most_active_value: NseMover[] }
  horizon_meta: NseHorizonMeta[]
  horizons: Record<string, NseTradeIdea[]>
  universe_size: number
  warnings: string[]
}

export type NseStockSnapshot = {
  symbol: string
  ltp: number | null
  open: number | null
  high: number | null
  low: number | null
  prev_close: number | null
  pct_change: number | null
  volume: number | null
  avg_volume: number | null
  volume_vs_avg_pct: number | null
  ma20: number | null
  ma50: number | null
  ma200: number | null
  high52: number | null
  low52: number | null
  pos52: number | null
  perf_1w: number | null
  perf_1m: number | null
  perf_6m: number | null
  perf_1y: number | null
  ann_vol_pct: number | null
  quote_time: string | null
}

export type NseStockDetail = {
  snapshot: NseStockSnapshot
  evaluations: NseTradeIdea[]
  disclaimer: string
  warnings: string[]
}

export type NseDashboardResponse =
  | { status: 'loading' }
  | { status: 'ready'; stale: boolean; data: NseDashboard }

export async function getNseMcpDashboard(token: string): Promise<NseDashboardResponse> {
  const res = await fetch(`${BASE}/api/v1/nse-mcp/dashboard`, { headers: authHeaders(token) })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Failed to load NSE MCP dashboard') }
  return res.json()
}

export async function getNseMcpStock(token: string, symbol: string): Promise<NseStockDetail> {
  const res = await fetch(`${BASE}/api/v1/nse-mcp/stocks/${encodeURIComponent(symbol)}`, { headers: authHeaders(token) })
  if (!res.ok) { const b = await res.json().catch(() => ({})); throw new Error((b as { detail?: string }).detail ?? 'Failed to load stock') }
  return res.json()
}

// ── Agentic paper trading (simulated only) ───────────────────────────────────

export const AGENTIC_BANNER = 'PAPER TRADE – SIMULATED – NO REAL MONEY'

async function agenticFetch<T>(token: string, path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}/api/v1/agentic-paper${path}`, {
    ...init,
    headers: { ...authHeaders(token), ...(init?.body ? { 'Content-Type': 'application/json' } : {}) },
  })
  if (res.status === 404) throw new ApiError('Agentic paper trading is disabled on this server', 404)
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new ApiError((b as { detail?: string }).detail ?? `Request failed (${res.status})`, res.status)
  }
  return res.json()
}

export type AgenticOverview = {
  starting_capital: number | null; available_cash: number | null; invested: number; equity: number
  peak_equity: number; realized_pnl: number; daily_pnl: number; weekly_pnl: number
  open_positions: number; closed_trades: number; win_rate: number | null
  paused: boolean; emergency_stop: boolean; mode: string
  trading_window?: { status: 'OPEN' | 'CLOSED'; now: string; next_open: string | null; session: string }
}
export type AgenticPosition = {
  symbol: string; sector: string; side: string; strategy: string; quantity: number
  avg_entry: number | null; stop_loss: number | null; target1: number | null; target2: number | null
  target1_hit: boolean; invested: number | null; opened_at: string
}
export type AgenticTrade = {
  symbol: string; strategy: string; quantity: number; entry_price: number | null; exit_price: number | null
  exit_reason: string; gross_pnl: number | null; fees: number | null; net_pnl: number | null; closed_at: string
}
export type AgenticOrder = {
  id: string; symbol: string; side: string; product: string; order_type: string; strategy: string
  status: string; requested_quantity: number; filled_quantity: number; requested_price: number | null
  executed_price: number | null; fees: number | null; reason: string | null; created_at: string
}
export type AgenticLedger = {
  reconciles: boolean; issues: string[]
  entries: { kind: string; symbol: string | null; quantity: number; cash_delta: number | null; ref: string; created_at: string }[]
}
export type AgenticPrediction = {
  id: string; symbol: string; horizon: string; predicted_at: string; reference_price: number | null
  predicted_price: number | null; expected_return_pct: number | null; prob_up: number | null
  prob_down: number | null; ai_score: number; decision: string; model_version: string | null; explanation: string
}
export type AgenticScan = {
  run_id: string; status: string; universe_size: number; started_at: string
  summary: {
    scored?: number; buy_candidates?: number; sell_candidates?: number
    top_bullish?: { symbol: string; score: number }[]; top_bearish?: { symbol: string; score: number }[]
    horizon_screens?: Record<string, string[]>; data_note?: string
  } | null
  error: string | null
} | null
export type AgenticEmail = {
  category: string; subject: string; status: string; attempts: number; last_error: string | null
  created_at: string; sent_at: string | null
}
export type AgenticRiskEvent = { code: string; symbol: string | null; message: string; created_at: string }
export type AgenticActivity = { agent: string; action: string; symbol: string | null; detail: unknown; created_at: string }

export const getAgenticOverview = (t: string) => agenticFetch<AgenticOverview>(t, '/overview')
export const getAgenticPositions = (t: string) => agenticFetch<AgenticPosition[]>(t, '/positions')
export const getAgenticTrades = (t: string) => agenticFetch<AgenticTrade[]>(t, '/trades?limit=200')
export const getAgenticOrders = (t: string) => agenticFetch<AgenticOrder[]>(t, '/orders?limit=200')
export const getAgenticLedger = (t: string) => agenticFetch<AgenticLedger>(t, '/ledger')
export const getAgenticPredictions = (t: string) => agenticFetch<AgenticPrediction[]>(t, '/predictions')
export const getAgenticScan = (t: string) => agenticFetch<AgenticScan>(t, '/scanner/latest')
export const getAgenticEmails = (t: string) => agenticFetch<AgenticEmail[]>(t, '/emails')
export const getAgenticRisk = (t: string) => agenticFetch<AgenticRiskEvent[]>(t, '/risk-events')
export const getAgenticActivity = (t: string) => agenticFetch<AgenticActivity[]>(t, '/activity')
export const getAgenticAccuracy = (t: string) =>
  agenticFetch<{ evaluated: number; directional_accuracy: number | null; mae_return_pct: number | null }>(t, '/accuracy')
export const agenticControl = (t: string, action: 'pause' | 'start' | 'stop_all') =>
  agenticFetch<{ paused: boolean; emergency_stop: boolean }>(t, '/control', {
    method: 'POST', body: JSON.stringify({ action }),
  })
export const agenticScan = (t: string) =>
  agenticFetch<{ run_id: string; status: string }>(t, '/scan', {
    method: 'POST', body: JSON.stringify({ place_orders: true }),
  })
export const agenticEvaluate = (t: string) =>
  agenticFetch<{ evaluated: number }>(t, '/outcomes/evaluate', { method: 'POST' })

// ── Research and candidates (read-only analysis; no orders) ──────────────────

export type ResearchHorizon = {
  predicted_price: number; expected_return_pct: number; interval_low_price: number
  interval_high_price: number; prob_up: number; prob_down: number; target_date: string
}
export type ResearchCandidate = {
  symbol: string; side: 'BUY' | 'SELL'; score: number; band: string; probability: number
  prob_up: number; prob_down: number; expected_return_pct: number; predicted_price: number
  entry: number; stop_loss: number; target1: number; target2: number; risk_reward: number
  atr_pct: number | null; rsi14: number | null; trend: string; target_date: string; reason: string
}
export type ResearchPrediction = {
  symbol: string; reference_price: number; atr_pct: number | null; rsi14: number | null
  ai_score?: number | null; ai_side?: 'BUY' | 'SELL' | null; ai_band?: string | null
  daily?: ResearchHorizon | null; weekly?: ResearchHorizon | null; monthly?: ResearchHorizon | null
}
export type ResearchSummary = {
  job_id: string; finished_at: string | null; kind: string; universe_size: number; as_of: string | null
  analyzed: number; skipped_count: number; models_active: Record<string, string>
  mood: Record<string, unknown>
  models: Record<string, { version?: string; error?: string; metrics?: Record<string, unknown> }>
  candidates_next_session: ResearchCandidate[]
  predictions: ResearchPrediction[]
  sync: { synced: number; failed: Record<string, string> }
} | null
export type ResearchJob = {
  job_id: string; kind: string; status: 'RUNNING' | 'DONE' | 'FAILED'; progress: string | null
  started_at: string; finished_at: string | null; error: string | null
}
export type ResearchStock = {
  symbol: string; atr14: number | null; rsi14: number | null
  bars: { date: string; open: number; high: number; low: number; close: number; volume: number }[]
  snapshot: Record<string, number | string | null> | null
}
export type TargetTracker = {
  target_band_pct: [number, number]; days_traded: number; days_in_band: number
  average_daily_return_pct: number | null; series: { date: string; net_pnl: number; return_pct: number }[]; note: string
}

export const getResearchLatest = (t: string) => agenticFetch<ResearchSummary>(t, '/research/latest')
export const getResearchJob = (t: string, id: string) => agenticFetch<ResearchJob>(t, `/research/jobs/${id}`)
export const startResearch = (t: string) =>
  agenticFetch<{ job_id: string; status: string }>(t, '/research/run', { method: 'POST', body: JSON.stringify({ sync: true, months: 13 }) })
export const getResearchStock = (t: string, symbol: string) =>
  agenticFetch<ResearchStock>(t, `/research/stock/${encodeURIComponent(symbol)}`)
export const getTargetTracker = (t: string) => agenticFetch<TargetTracker>(t, '/target-tracker?days=60')

export const getResearchLtp = (t: string, symbols: string[]) =>
  agenticFetch<{ prices: Record<string, { ltp: number; pct_change: number | null; as_of: string | null }> }>(
    t, `/research/ltp?symbols=${encodeURIComponent(symbols.join(','))}`,
  )

export type SavedCall = {
  id: string; time: string; symbol: string; side: 'BUY' | 'SELL'; source: string
  ltp_at_call: number | null; expected_price: number | null; expected_return_pct: number | null
  ai_score: number | null; prob_up: number | null; prob_down: number | null
  stop_loss: number | null; target1: number | null; target2: number | null; reason: string
}
export const getSavedCalls = (t: string, side: 'ALL' | 'BUY' | 'SELL') =>
  agenticFetch<SavedCall[]>(t, `/calls?side=${side}&limit=200`)

export type DailySummary = {
  date: string; scans_completed: number; eligible_for_trade: string[]; orders_placed: string[]
  reasons: string[]; text: string
}
export const getDailySummary = (t: string, day?: string) =>
  agenticFetch<DailySummary>(t, `/daily-summary${day ? `?day=${encodeURIComponent(day)}` : ''}`)

export type AgentStatus = {
  id: string; label: string; schedule: string; last_run: string | null
  status: 'OK' | 'SKIPPED' | 'FAILED' | 'NOT RUN YET'; detail: string | null
}
export const getAgentStatuses = (t: string) => agenticFetch<AgentStatus[]>(t, '/agents')

// Insights: missed opportunities, decision quality, capital allocation and the optimizer.
export type MissedItem = {
  symbol: string; horizon: string; decision: 'BUY' | 'SELL'; ai_score: number; predicted_at: string
  reference_price: number; reason: string
  outcome: { return_pct: number; target_hit: boolean | null; stop_hit: boolean | null } | null
}
export type MissedOpportunities = {
  days: number; min_score: number; count: number; evaluated: number; would_have_hit_target: number; items: MissedItem[]
}
export type QualityGroup = {
  horizon: string; decision: string; band: string; n: number
  direction_accuracy: number; target_rate: number; stop_rate: number
}
export type DecisionQuality = { days: number; min_sample: number; groups: QualityGroup[]; alerts: string[] }
export type Allocation = {
  cash: number; starting_capital: number; invested: number; max_exposure: number; exposure_used_pct: number
  open_positions: number; max_open_positions: number
  loss_budgets: { daily: { limit: number; used: number }; weekly: { limit: number; used: number } }
  by_strategy: { strategy: string; open_positions: number; invested: number; share_of_invested_pct: number
    closed_trades: number; win_rate: number | null; net_pnl: number }[]
}
export type OptimizerSetting = {
  key: string; label: string; default: number; current: number; applied: boolean
  suggestion: { suggested: number; reason: string; sample: number } | null
}
export type Optimizer = {
  window_days: number; min_sample: number; stats: Record<string, unknown>
  suggestions: { key: string; suggested: number; reason: string; sample: number }[]
  settings: OptimizerSetting[]; note: string
}
export const getInsightsMissed = (t: string, days = 7) =>
  agenticFetch<MissedOpportunities>(t, `/insights/missed?days=${days}`)
export const getInsightsQuality = (t: string, days = 30) =>
  agenticFetch<DecisionQuality>(t, `/insights/quality?days=${days}`)
export const getInsightsAllocation = (t: string) => agenticFetch<Allocation>(t, '/insights/allocation')
export const getInsightsOptimizer = (t: string) => agenticFetch<Optimizer>(t, '/insights/optimizer')
export const setInsightsSetting = (t: string, key: string, applied: boolean) =>
  agenticFetch<{ key: string; applied: boolean }>(t, '/insights/settings', {
    method: 'POST', body: JSON.stringify({ key, applied }),
  })

// Market regime: rule-based classification from daily index bars (observed data, not a forecast).
export type Regime = {
  as_of: string; trend: string; volatility: string; confidence: 'high' | 'medium' | 'low'
  strategy_hints: string[]; volatility_note: string; evidence: Record<string, unknown>
  computed_at: string; source: string
}
export const getRegimeCurrent = (t: string) => agenticFetch<Regime | { detail: string }>(t, '/regime/current')
export const getRegimeHistory = (t: string, days = 60) => agenticFetch<Regime[]>(t, `/regime/history?days=${days}`)

// Multi-timeframe alignment for one NSE stock (closed candles only; observed data, not a forecast).
export type MtfFrame = {
  status: 'ok' | 'incomplete' | 'missing'; bars?: number; score?: number | null; trend?: string
  rsi14?: number | null; adx14?: number | null; macd_hist?: number | null; atr14_pct?: number | null
  momentum_10_pct?: number | null; support_20?: number; resistance_20?: number; breakout?: string
  relative_volume?: number | null
}
export type MtfAnalysis = {
  symbol: string; alignment_score: number | null; label: 'bullish' | 'bearish' | 'mixed' | 'insufficient_data'
  weights: Record<string, number>; weight_used: number; excluded_timeframes: string[]; incomplete: boolean
  timeframes: Record<string, MtfFrame>; source: string; as_of: string
}
export const getMultiTimeframe = (t: string, symbol: string) =>
  agenticFetch<MtfAnalysis>(t, `/mtf/${encodeURIComponent(symbol)}`)

// Early opportunity radar: a watch item from daily bars. It never authorizes a trade.
export type EarlyOpportunity = {
  symbol: string; status: 'ok' | 'insufficient_data'; direction?: 'bullish' | 'bearish' | 'none'; score: number | null
  signals?: Record<string, boolean>
  evidence?: { atr_vs_60d_median: number | null; volume_ratio_3d_vs_20d: number | null; return_5d_pct: number
    return_10d_pct: number; return_20d_pct: number; relative_strength: Record<string, number> | null }
  entry_confirmation?: string; invalidation?: string; authorizes_trade: false; note: string; source: string; as_of: string
}
export const getEarlyOpportunity = (t: string, symbol: string) =>
  agenticFetch<EarlyOpportunity>(t, `/early/${encodeURIComponent(symbol)}`)

// Model lab: challengers, champion, promotion (admin approval) and drift checks.
export type ModelRow = {
  version_id: string; version: string; algorithm: string; status: 'champion' | 'challenger' | 'retired'
  trained_at: string; promoted_by: string | null; promoted_at: string | null; train_rows: number
  metrics: { test_rows?: number; directional_accuracy?: number; brier_up?: number; log_loss?: number
    f1_up?: number; calibration_ece_up?: number; signal?: { expectancy_pct?: number | null; profit_factor?: number | null; max_drawdown_pct?: number | null; signals?: number }
    vs_champion?: { brier_up_delta: number | null; directional_accuracy_delta: number | null; log_loss_delta: number | null; promotion_gates: Record<string, boolean> } }
  top_features: { feature: string; importance: number }[]
}
export type DriftCheck = { kind: string; metric: string; value: number; status: 'OK' | 'WATCH' | 'ALERT'; watch: number; alert: number }
export type DriftReport = { horizon: string; version: string; checks: DriftCheck[]; overall: 'OK' | 'WATCH' | 'ALERT'; note: string }
export const getModelLeaderboard = (t: string, horizon: string) =>
  agenticFetch<ModelRow[]>(t, `/models/leaderboard?horizon=${horizon}`)
export const getModelDrift = (t: string, horizon: string) =>
  agenticFetch<DriftReport>(t, `/models/drift?horizon=${horizon}`)
export const promoteModel = (t: string, versionId: string, note: string) =>
  agenticFetch<{ version: string; horizon: string; replaced: string | null }>(t, `/models/${versionId}/promote`, {
    method: 'POST', body: JSON.stringify({ note }),
  })

// Renew the signed-in session with the stored refresh token. Returns the new access token, or
// null when there is no refresh token or the server rejects it (the user must sign in again).
export async function refreshSession(): Promise<string | null> {
  if (typeof window === 'undefined') return null
  const refresh = window.localStorage.getItem('mts_refresh')
  if (!refresh) return null
  const res = await fetch(`${BASE}/api/v1/auth/refresh`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh_token: refresh }),
  })
  if (!res.ok) {
    window.localStorage.removeItem('mts_refresh')
    return null
  }
  const body = (await res.json()) as { access_token: string; refresh_token?: string }
  window.localStorage.setItem('mts_token', body.access_token)
  if (body.refresh_token) window.localStorage.setItem('mts_refresh', body.refresh_token)
  return body.access_token
}

// Win-rate report for closed paper trades (paper results, not a forecast).
export type WinRateStats = {
  trades: number; wins: number; win_rate_pct: number | null; avg_win: number | null; avg_loss: number | null
  expectancy: number | null; profit_factor: number | null; net_pnl: number; reliable: boolean
}
export type WinRateReport = {
  overall: WinRateStats
  by_strategy: Record<string, WinRateStats>
  by_exit_reason: Record<string, WinRateStats>
  by_time_of_day: Record<string, WinRateStats>
  min_reliable_trades: number
  note: string
}
export const getWinRate = (t: string) => agenticFetch<WinRateReport>(t, '/winrate')

// Real-time market intelligence snapshot (observed NSE data; sources may be unavailable).
export type MarketIntel = {
  as_of: string
  breadth: { date: string; advances: number; declines: number; unchanged: number; total_stocks: number; ad_ratio: number | null } | null
  indices: { name: string; close: number | null; pct_change: number; points_change: number | null }[]
  top_indices: MarketIntel['indices']
  bottom_indices: MarketIntel['indices']
  movers: { symbol: string; move_pct: number; ltp: number | null }[]
  vix: { last: number | null; pct_change: number | null } | null
  sources: { breadth: boolean; indices: boolean; movers: boolean }
  note: string
}
export const getMarketIntel = (t: string) => agenticFetch<MarketIntel>(t, '/market-intel')

// Hourly market summary (09:00-16:00 IST): headline, points, watch list and status.
export type MarketSummary = {
  logged_at: string
  as_of: string
  headline: string
  points: string[]
  status: { session: string; engine: string }
  watch: { symbol: string; move_pct: number; ltp: number | null }[]
  indices: { top: { name: string; pct_change: number }[]; bottom: { name: string; pct_change: number }[] }
  breadth: { advances: number; declines: number; ad_ratio: number | null } | null
  vix: { last: number | null; pct_change: number | null } | null
  regime: { trend: string; volatility: string; confidence: number } | null
}
export const getMarketSummaries = (t: string) =>
  agenticFetch<MarketSummary[]>(t, '/market-summary?limit=24')

// Multi-timeframe sweep: the top three stocks by alignment score, with the ranking behind them.
export type MtfPick = {
  symbol: string
  alignment_score: number | null
  label: string | null
  incomplete: boolean
  excluded_timeframes: string[]
  timeframes: Record<string, { trend: string | null; score: number | null; breakout: string | null; relative_volume: number | null }>
}
export type MtfTop = {
  as_of?: string
  universe?: number
  scored?: number
  not_finished?: number
  top: MtfPick[]
  ranking?: MtfPick[]
  note?: string
  source?: string
}
export const getMtfTop = (t: string) => agenticFetch<MtfTop>(t, '/mtf-top')

// Early-opportunity sweep: bullish and bearish daily setups over the universe, ranked by score.
export type EarlyPick = {
  symbol: string
  direction: 'bullish' | 'bearish' | 'none'
  score: number | null
  signals: Record<string, boolean> | null
  entry_confirmation: string | null
  invalidation: string | null
}
export type EarlyTop = {
  as_of?: string
  universe?: number
  scored?: number
  not_finished?: number
  bullish_count?: number
  bearish_count?: number
  bullish: EarlyPick[]
  bearish: EarlyPick[]
  note?: string
  source?: string
}
export const getEarlyTop = (t: string) => agenticFetch<EarlyTop>(t, '/early-top')

// BTST evidence: today's candidates with factor breakdown, next to the replay validation.
export type BtstIntel = {
  status: string
  scan_started_at: string | null
  candidates: {
    symbol: string
    status: string
    score: number | null
    eligible: boolean
    factors: Record<string, boolean>
    evidence: Record<string, number | null>
    levels: { call_price: number | null; stop: number | null; expected_price: number | null; target_pct: number | null }
  }[]
  candidates_truncated: boolean
  calls: {
    symbol: string
    score: number
    ltp: number | null
    ltp_change_pct: number | null
    call_price: number | null
    stop: number | null
    expected_price: number | null
    target_pct: number | null
    target_days: number
  }[]
  validation: {
    generated_on: string
    method: string
    verdict: string
    period: string[]
    out_of_sample_from: string
    gates: Record<'btst' | 'swing', Record<'selection' | 'out_of_sample', BtstStat>>
    controls_same_rules_no_gate: Record<'btst' | 'swing', Record<'selection' | 'out_of_sample', BtstStat>>
  }
  note: string
}
type BtstStat = {
  trades: number
  hit_rate_pct: number
  hit_rate_ci95_pct: [number, number]
  expectancy_r: number
  expectancy_ci95_r: [number, number]
}
export const getBtstIntel = (t: string) => agenticFetch<BtstIntel>(t, '/btst-intel')

export type BtstCallHistory = {
  period: 'day' | 'week' | 'month' | 'year'
  from: string
  to: string
  summary: {
    calls: number
    open: number
    closed: number
    target: number
    stop: number
    time: number
    win_rate_pct: number | null
    avg_return_pct: number | null
  }
  calls: {
    symbol: string
    call_date: string
    call_price: number
    stop: number
    target: number
    target_pct: number
    target_days: number
    score: number
    status: string
    exit_date: string | null
    exit_price: number | null
    return_pct: number | null
  }[]
}
export const getBtstCalls = (t: string, period: BtstCallHistory['period']) =>
  agenticFetch<BtstCallHistory>(t, `/btst-calls?period=${period}`)

// Swing evidence: latest scan's swing candidates with levels, next to the gate-against-control replay.
export type SwingIntel = {
  status: string
  scan_started_at: string | null
  candidates: {
    symbol: string
    status: string
    score: number | null
    eligible: boolean
    factors: Record<string, boolean>
    levels: { entry: number | null; stop: number | null; target: number | null }
  }[]
  candidates_truncated: boolean
  validation: BtstIntel['validation']
  note: string
}
export const getSwingIntel = (t: string) => agenticFetch<SwingIntel>(t, '/swing-intel')

// Intraday evidence: today's intraday paper orders, next to the five-minute replay validation.
export type IntradayStat = {
  trades: number
  hit_rate_pct: number
  hit_rate_ci95_pct: [number, number]
  expectancy_r: number
  expectancy_ci95_r: [number, number]
  enough_sample: boolean
}
export type IntradayIntel = {
  status: string
  date: string
  orders_today: {
    time: string; symbol: string; side: string; strategy: string
    requested_price: number | null; executed_price: number | null
    quantity: number; filled_quantity: number; status: string; reason: string | null
  }[]
  validation: {
    generated_on: string
    method: string
    verdict: string
    selection_period: string[]
    test_period: string[]
    symbols_fetched: number
    days: number
    baseline: { out_of_sample: { overall: IntradayStat } }
    session_windows_out_of_sample: Record<string, { overall: IntradayStat }>
  }
  note: string
}
export const getIntradayIntel = (t: string) => agenticFetch<IntradayIntel>(t, '/intraday-intel')

// Market breadth and sector rotation. Market-wide figures from NSE; stock-level figures from the stocks with stored history.
export type BreadthSnapshot = {
  as_of: string
  market_wide: {
    as_of: string | null; advancing: number | null; declining: number | null; unchanged: number | null
    ad_ratio: number | null; new_52w_highs: number | null; new_52w_lows: number | null
    benchmark_name: string | null; benchmark_pct: number | null
  } | null
  divergence: { state: string; message: string }
  universe: { stocks_with_history: number; stocks_with_sector: number; note: string }
  universe_breadth: {
    stocks: number; advancing: number; declining: number; unchanged: number
    advance_decline_ratio: number | null; pct_above_ema20: number | null; pct_above_ema50: number | null
    pct_above_ema200: number | null; new_highs: number; new_lows: number
  }
  volume_breadth: { stocks: number; pct_volume_above_20d_avg: number | null; pct_heavy_volume_advancing: number | null }
  sectors: {
    sector: string; stocks: number; rel_day_pct: number | null; rel_week_pct: number | null
    rel_month_pct: number | null; breadth_advancing_pct: number | null; volume_ratio: number | null; state: string
  }[]
  sources: { market_wide: boolean; index_history: boolean; stock_history: boolean }
}
export const getBreadth = (t: string) => agenticFetch<BreadthSnapshot>(t, '/breadth')

// Call tracker: BTST, swing and intraday calls with target date, target price, target % and open or closed status.
export type TrackedCall = {
  horizon: 'btst' | 'swing' | 'intraday'
  symbol: string
  call_date: string
  target_date: string | null
  call_price: number
  stop: number
  target: number
  target_pct: number | null
  score: number | null
  state: 'OPEN' | 'CLOSED'
  result: 'TARGET' | 'STOP' | 'TIME' | null
  exit_date: string | null
  exit_price: number | null
  return_pct: number | null
  traded: boolean
  traded_date: string | null
}
export type CallSummary = {
  calls: number; open: number; closed: number; target: number; stop: number; time: number
  win_rate_pct: number | null; avg_return_pct: number | null
}
export type CallTracker = {
  period: string; from: string; to: string
  summary: Record<string, CallSummary>
  calls: TrackedCall[]
}
export const getCallTracker = (t: string, period: string, horizon: string) =>
  agenticFetch<CallTracker>(t, `/call-tracker?period=${period}&horizon=${horizon}`)

// Global markets and commodities. Each source states what it has; items with no connected source are listed as unavailable.
export type GlobalMarkets = {
  as_of: string
  index_groups: Record<string, { name: string | null; region: string | null; price: number | null; change_pct: number | null }[]>
  commodities: { key: string; name: string; kind: string; price: number | null; change_pct: number | null }[]
  not_available: { item: string; reason: string }[]
  sources: { indices: boolean; commodities: boolean }
  note: string
}
export const getGlobalMarkets = (t: string) => agenticFetch<GlobalMarkets>(t, '/global-markets')

// Execution quality of paper orders: fill rate, simulated slippage, fees, rejects and reasons.
export type ExecBlock = {
  orders: number; fill_rate_pct: number | null; reject_rate_pct: number | null; partial_fill_pct: number | null
  mean_slippage_bps: number | null; p90_abs_slippage_bps: number | null; worst_slippage_bps: number | null
  fees_pct_of_gross: number | null
}
export type ExecutionQuality = {
  period: string; from: string; to: string
  overall: ExecBlock
  by_strategy: Record<string, ExecBlock>
  reject_reasons: { reason: string; count: number }[]
  note: string
}
export const getExecutionQuality = (t: string, period: string) =>
  agenticFetch<ExecutionQuality>(t, `/execution-quality?period=${period}`)

// Market opening and closing intelligence from NSE's open and closing bell data.
export type SessionIntel = {
  as_of: string
  opening: {
    status: string; as_of?: string; live?: boolean; benchmark?: string | null; open?: number | null
    previous_close?: number | null
    gap?: { status: string; gap_pct?: number; type?: string; large?: boolean; note?: string }
    breadth?: { status: string; advancing_pct?: number; label?: string }
    top_indices?: { name: string | null; pct_change: number | null }[]
    bottom_indices?: { name: string | null; pct_change: number | null }[]
    usd_inr_futures?: number | null
  }
  closing: {
    status: string; as_of?: string; final?: boolean; benchmark_close?: number | null
    day_high?: number | null; day_low?: number | null; change_pct?: number | null
    close_location?: { status: string; position_pct?: number; label?: string }
    breadth?: { status: string; advancing_pct?: number; label?: string }
    sectors_rose?: number | null; sectors_fell?: number | null
    hero?: { name?: string; percChange?: number } | null; villain?: { name?: string; percChange?: number } | null
    vix?: number | null; vix_change_pct?: number | null
  }
  note: string
}
export const getSessionIntel = (t: string) => agenticFetch<SessionIntel>(t, '/session-intel')

// Corporate events (scheduled corporate actions) and catalysts. News has no connected feed.
export type Catalysts = {
  as_of: string
  scheduled: { symbol: string; ex_date: string; kind: string; purpose: string | null; timing: 'UPCOMING' | 'RECENT' }[]
  scheduled_counts: { upcoming: number; recent: number }
  stocks_checked: number
  stocks_unavailable: string[]
  news: { status: string; note: string }
  note: string
}
export const getCatalysts = (t: string) => agenticFetch<Catalysts>(t, '/catalysts')

// MTS PRO: independent paper competition. Read-only; nothing here places an order.
export type MtsProLeaderboard = {
  agents: {
    key: string; name: string; capital: number; open_positions: number
    trades: number; net_pnl: number; net_return_pct: number | null; win_rate_pct: number | null
    profit_factor: number | null; expectancy: number | null; max_drawdown: number; max_consecutive_losses: number
    enough_sample: boolean
  }[]
  ranking_note: string
}
export type MtsProTrade = {
  agent: string; symbol: string; side: string; entry_date: string; entry_time: string
  call_price: number; entry: number; stop: number; target: number; quantity: number; invested: number
  status: string; exit_time: string | null; exit_price: number | null; exit_reason: string | null
  net_pnl: number | null; pnl_pct: number | null; balance_after: number
}
// MTS PRO has its own route, /api/v1/mts-pro, so it gets its own helper (not the agentic-paper one).
async function mtsProFetch<T>(token: string, path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}/api/v1/mts-pro${path}`, {
    ...init,
    headers: { ...authHeaders(token), ...(init?.body ? { 'Content-Type': 'application/json' } : {}) },
  })
  if (!res.ok) {
    const b = await res.json().catch(() => ({}))
    throw new ApiError((b as { detail?: string }).detail ?? `Request failed (${res.status})`, res.status)
  }
  return res.json() as Promise<T>
}
export const getMtsProLeaderboard = (t: string) => mtsProFetch<MtsProLeaderboard>(t, '/leaderboard')
export const getMtsProTrades = (t: string) => mtsProFetch<MtsProTrade[]>(t, '/trades?limit=100')

// SGLT (Stage-Gated Level Trading): paper-only snapshot, rebuilt after each close.
export type SgltScan = {
  symbol: string; as_of: string; reference: number; level1: number; level2: number
  distance_to_level1_pct: number; trigger: string; entry_gate: string; score: number
}
export type SgltTrade = {
  symbol: string; entry_date: string; exit_date: string; entry: number; exit: number
  reason: string; partial_taken: boolean; days_held: number; score: number; return_pct: number
}
export type SgltSnapshot = {
  status: string; note?: string; built_at?: string; index_as_of?: string; index_above_50d?: boolean
  assumptions?: Record<string, number | string>
  scan?: SgltScan[]
  backtest?: {
    summary: { trades: number; win_rate_pct: number | null; avg_return_pct: number | null
      total_return_pct: number; profit_factor: number | null }
    trades: SgltTrade[]
  }
  source?: string
}
export const getMtsProSglt = (t: string) => mtsProFetch<SgltSnapshot>(t, '/sglt')

// MTS PRO snapshot: agents, open positions and the watchlist from the latest cycle.
export type MtsProSnapshot = {
  agents: MtsProLeaderboard['agents']
  open_positions: { agent: string; symbol: string; side: string; entry: number; stop: number; target: number; quantity: number; entry_time: string }[]
  market: {
    as_of: string | null
    watchlist: { symbol: string; last: number; change_pct: number | null; vwap: number; rsi: number | null; trend: string; signals: string[]; bars: number[]; vwap_line: number[] }[]
  }
}
export const getMtsProSnapshot = (t: string) => mtsProFetch<MtsProSnapshot>(t, '/snapshot')

// MTS PRO backtest runs: five-minute, last 60 days (data source limit).
export type MtsProBacktestTrade = {
  agent: string; symbol: string; day: string; side?: string; fill: number; exit: number
  exit_day?: string; outcome: string; r_net: number; pnl_inr: number
}
export type MtsProBacktestAgent = {
  trades: number; win_rate_pct: number | null; expectancy_r: number | null; expectancy_gross_r?: number
  average_cost_r?: number; profit_factor: number | null; pnl_inr: number; max_drawdown_inr: number
  enough_sample: boolean
}
export type MtsProBacktest = {
  id: string; horizon: 'intraday' | 'daily'; status: 'RUNNING' | 'DONE' | 'FAILED'; error: string | null
  created_at: string; finished_at: string | null
  interval: string; lookback_days: number; symbols: number; days: number; first_day: string | null; last_day: string | null
  cost_pct_round_trip: number; risk_per_trade_inr: number
  summary: Record<string, MtsProBacktestAgent>
  trades: MtsProBacktestTrade[]
  note: string
}
export const getMtsProBacktestLatest = (t: string, horizon: 'intraday' | 'daily') =>
  mtsProFetch<MtsProBacktest>(t, `/backtests/latest?horizon=${horizon}`)
export const startMtsProBacktest = (t: string, horizon: 'intraday' | 'daily') =>
  mtsProFetch<{ id: string; status: string; already_running: boolean }>(t, `/backtests?horizon=${horizon}`, { method: 'POST' })
