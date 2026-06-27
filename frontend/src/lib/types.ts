export type Strategy = 'COVERED_CALL' | 'CASH_SECURED_PUT'
export type PositionStatus =
  | 'OPEN'
  | 'CLOSED_EXPIRED'
  | 'CLOSED_BOUGHT_BACK'
  | 'ASSIGNED'
  | 'ROLLED'
  | 'NEEDS_REVIEW'

export interface OptionPosition {
  id: number
  user_id: number
  stock_id: number | null
  strategy: Strategy
  status: PositionStatus
  symbol: string
  contracts: number
  strike: string
  expiration: string
  open_date: string
  premium_received: string
  fees: string
  close_date: string | null
  close_cost: string | null
  assigned: boolean
  rolled_to_id: number | null
  notes: string | null
}

export interface KPIs {
  total_premium_mtd: string
  total_premium_ytd: string
  total_premium_all_time: string
  realized_pnl: string
  unrealized_pnl: string
  open_positions_count: number
  win_rate: string
}

export interface MonthlyIncome {
  year: number
  month: number
  total_premium: string
}

export interface PnlPoint {
  date: string
  cumulative_pnl: string
}

export interface Stock {
  id: number
  user_id: number
  symbol: string
  shares_owned: string
  avg_cost_basis: string | null
  cash_reserved_for_puts: string
  notes: string | null
  created_at: string
}

export interface Quote {
  symbol: string
  price: string
  bid: string | null
  ask: string | null
  volume: number | null
  open: string | null
  high: string | null
  low: string | null
  prev_close: string | null
  market_cap: number | null
  delayed: boolean
}

export interface Candle {
  date: string
  open: string
  high: string
  low: string
  close: string
  volume: number
}

export interface OptionContract {
  strike: string
  last_price: string | null
  bid: string | null
  ask: string | null
  volume: number | null
  open_interest: number | null
  implied_volatility: number | null
  delta: number | null
  in_the_money: boolean
}

export interface OptionChain {
  symbol: string
  expiration: string
  calls: OptionContract[]
  puts: OptionContract[]
}

export interface TradeModel {
  symbol: string
  strategy: Strategy
  strike: string
  expiration: string
  contracts: number
  dte: number
  mark_price: string
  total_premium: string
  capital_at_risk: string
  return_on_capital: string
  annualized_yield: string
  breakeven: string
}

export type EntryType =
  | 'PREMIUM_IN'
  | 'BUYBACK_OUT'
  | 'FEE'
  | 'ASSIGNMENT'
  | 'DIVIDEND'
  | 'STOCK_PNL'
  | 'ADJUSTMENT'

export interface LedgerEntry {
  id: number
  user_id: number
  position_id: number | null
  entry_type: EntryType
  amount: string
  currency: string
  occurred_on: string
  created_at: string
  memo: string | null
  symbol: string | null
  strategy: Strategy | null
  position_status: PositionStatus | null
}

export interface YearlySummary {
  year: number
  realized_pnl: string
  premium_in: string
  buybacks: string
  fees: string
  stock_pnl: string
  dividends: string
  adjustments: string
}

export interface UserSettings {
  default_fee_per_contract: string
  display_currency: string
}

export interface UpcomingPosition {
  id: number
  symbol: string
  strategy: Strategy
  status: PositionStatus
  strike: string
  expiration: string
  contracts: number
  premium_received: string
  fees: string
  dte: number
  needs_review: boolean
}

export interface UpcomingExpirations {
  expires_soon: UpcomingPosition[]
  expires_later: UpcomingPosition[]
}

export type NotificationType = 'EXPIRY_REVIEW'

export interface Notification {
  id: number
  user_id: number
  notification_type: NotificationType
  message: string
  position_id: number | null
  read_at: string | null
  created_at: string
}
