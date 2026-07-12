import type {
  Candle,
  EntryType,
  KPIs,
  LedgerEntry,
  MonthlyIncome,
  Notification,
  OptionChain,
  OptionPosition,
  PnlPoint,
  Quote,
  Stock,
  Strategy,
  TradeModel,
  UpcomingExpirations,
  UserSettings,
  YearlySummary,
} from './types'

const BASE = '/api'

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, { credentials: 'include', ...init })
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return res.json() as Promise<T>
}

export const api = {
  // Dashboard
  kpis: () => apiFetch<KPIs>('/dashboard/kpis'),
  monthlyIncome: () => apiFetch<MonthlyIncome[]>('/dashboard/monthly-income'),
  pnlCurve: () => apiFetch<PnlPoint[]>('/dashboard/pnl-curve'),
  upcomingExpirations: (lookAheadDays = 30) =>
    apiFetch<UpcomingExpirations>(`/dashboard/upcoming-expirations?look_ahead_days=${lookAheadDays}`),

  // Positions & stocks
  positions: () => apiFetch<OptionPosition[]>('/positions'),
  createPosition: (data: {
    stock_id?: number | null
    strategy: Strategy
    symbol: string
    contracts: number
    strike: string
    expiration: string
    open_date: string
    premium_received: string
    fees?: string
    notes?: string
  }) =>
    apiFetch<OptionPosition>('/positions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),
  stocks: () => apiFetch<Stock[]>('/stocks'),

  // Market data
  quote: (symbol: string) => apiFetch<Quote>(`/market/quote/${symbol}`),
  history: (symbol: string, period = '1y') =>
    apiFetch<Candle[]>(`/market/history/${symbol}?period=${period}&interval=1d`),
  expirations: (symbol: string) => apiFetch<string[]>(`/market/expirations/${symbol}`),
  chain: (symbol: string, expiration: string) =>
    apiFetch<OptionChain>(`/market/chain/${symbol}/${expiration}`),

  // Ledger
  ledger: (params?: {
    year?: number
    symbol?: string
    entry_type?: EntryType
    strategy?: Strategy
  }) => {
    const q = new URLSearchParams()
    if (params?.year) q.set('year', String(params.year))
    if (params?.symbol) q.set('symbol', params.symbol)
    if (params?.entry_type) q.set('entry_type', params.entry_type)
    if (params?.strategy) q.set('strategy', params.strategy)
    const qs = q.toString()
    return apiFetch<LedgerEntry[]>(`/ledger${qs ? `?${qs}` : ''}`)
  },
  ledgerSummary: () => apiFetch<YearlySummary[]>('/ledger/summary'),
  ledgerExportUrl: (params?: {
    year?: number
    symbol?: string
    format?: 'csv' | 'xlsx'
  }) => {
    const q = new URLSearchParams()
    if (params?.year) q.set('year', String(params.year))
    if (params?.symbol) q.set('symbol', params.symbol)
    const qs = q.toString()
    const fmt = params?.format ?? 'csv'
    return `/api/ledger/export/${fmt}${qs ? `?${qs}` : ''}`
  },

  // Notifications
  notifications: (unreadOnly = false) =>
    apiFetch<Notification[]>(`/notifications${unreadOnly ? '?unread_only=true' : ''}`),
  markRead: (id: number) =>
    apiFetch<Notification>(`/notifications/${id}/read`, { method: 'PATCH' }),
  markAllRead: () =>
    fetch('/api/notifications/read-all', { credentials: 'include', method: 'POST' }),

  // Position lifecycle
  expirePosition: (id: number, closeDate: string) =>
    apiFetch<OptionPosition>(`/positions/${id}/expire`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ close_date: closeDate }),
    }),
  assignPosition: (id: number, closeDate: string, avgCostBasis?: string) =>
    apiFetch<OptionPosition>(`/positions/${id}/assign`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        close_date: closeDate,
        ...(avgCostBasis ? { avg_cost_basis: avgCostBasis } : {}),
      }),
    }),
  closePosition: (id: number, closeCost: string, fees: string, closeDate: string) =>
    apiFetch<OptionPosition>(`/positions/${id}/buy-to-close`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ close_cost: closeCost, fees, close_date: closeDate }),
    }),

  // Settings
  settings: () => apiFetch<UserSettings>('/settings'),
  updateSettings: (data: Partial<UserSettings>) =>
    apiFetch<UserSettings>('/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(data),
    }),

  // Trade modeler
  modelTrade: (params: {
    symbol: string
    strategy: Strategy
    strike: string
    expiration: string
    mark_price: string
    contracts?: number
    avg_cost_basis?: string
  }) => {
    const q = new URLSearchParams({
      symbol: params.symbol,
      strategy: params.strategy,
      strike: params.strike,
      expiration: params.expiration,
      mark_price: params.mark_price,
      contracts: String(params.contracts ?? 1),
      ...(params.avg_cost_basis ? { avg_cost_basis: params.avg_cost_basis } : {}),
    })
    return apiFetch<TradeModel>(`/market/model?${q}`)
  },
}
