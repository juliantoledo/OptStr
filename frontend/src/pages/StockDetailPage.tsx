import { useState, useMemo } from 'react'
import { useParams, Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import AppShell from '../components/AppShell'
import LogPositionModal from '../components/LogPositionModal'
import CandlestickChart, { StrikeLine } from '../components/CandlestickChart'
import ChainTable from '../components/ChainTable'
import QuotePanel from '../components/QuotePanel'
import TradeModeler from '../components/TradeModeler'
import { api } from '../lib/api'
import { dte, usd } from '../lib/fmt'
import type { OptionContract, Strategy } from '../lib/types'

type Period = '1mo' | '3mo' | '6mo' | '1y'
const PERIODS: { label: string; value: Period }[] = [
  { label: '1M', value: '1mo' },
  { label: '3M', value: '3mo' },
  { label: '6M', value: '6mo' },
  { label: '1Y', value: '1y' },
]

function netPnl(premiumReceived: string, fees: string, closeCost: string | null): number {
  return parseFloat(premiumReceived) - parseFloat(fees) - parseFloat(closeCost ?? '0')
}

export default function StockDetailPage() {
  const { symbol } = useParams<{ symbol: string }>()
  const sym = (symbol ?? '').toUpperCase()

  const [period, setPeriod] = useState<Period>('6mo')
  const [chainStrategy, setChainStrategy] = useState<Strategy>('COVERED_CALL')
  const [selectedExpiration, setSelectedExpiration] = useState<string | null>(null)
  const [selectedContract, setSelectedContract] = useState<OptionContract | null>(null)
  const [modelContracts, setModelContracts] = useState(1)
  const [isLogModalOpen, setIsLogModalOpen] = useState(false)
  const [prefillSource, setPrefillSource] = useState<'model' | 'header'>('header')

  // Market data queries
  const quote = useQuery({
    queryKey: ['quote', sym],
    queryFn: () => api.quote(sym),
    retry: false,
  })
  const history = useQuery({
    queryKey: ['history', sym, period],
    queryFn: () => api.history(sym, period),
    retry: false,
  })
  const expirations = useQuery({
    queryKey: ['expirations', sym],
    queryFn: () => api.expirations(sym),
    retry: false,
  })
  const chain = useQuery({
    queryKey: ['chain', sym, selectedExpiration],
    queryFn: () => api.chain(sym, selectedExpiration!),
    enabled: !!selectedExpiration,
    retry: false,
  })

  // Position data
  const positions = useQuery({ queryKey: ['positions'], queryFn: api.positions })
  const stocks = useQuery({ queryKey: ['stocks'], queryFn: api.stocks })

  const openPositions = (positions.data ?? []).filter(
    (p) => p.symbol === sym && p.status === 'OPEN',
  )
  const closedPositions = (positions.data ?? []).filter(
    (p) => p.symbol === sym && p.status !== 'OPEN' && p.status !== 'ROLLED',
  )
  const stockEntry = (stocks.data ?? []).find((s) => s.symbol === sym)

  // Strike lines for open positions
  const strikeLines = useMemo<StrikeLine[]>(
    () =>
      openPositions.map((pos) => ({
        price: parseFloat(pos.strike),
        label: `${pos.strategy === 'COVERED_CALL' ? 'CC' : 'CSP'} $${pos.strike}`,
        color: pos.strategy === 'COVERED_CALL' ? '#3b82f6' : '#a855f7',
      })),
    [openPositions],
  )

  // Trade model query — re-runs when selected contract changes
  const mid =
    selectedContract
      ? selectedContract.bid != null && selectedContract.ask != null
        ? ((parseFloat(selectedContract.bid) + parseFloat(selectedContract.ask)) / 2).toFixed(2)
        : selectedContract.last_price
      : null

  const tradeModel = useQuery({
    queryKey: [
      'model',
      sym,
      chainStrategy,
      selectedContract?.strike,
      selectedExpiration,
      mid,
      modelContracts,
      stockEntry?.avg_cost_basis,
    ],
    queryFn: () =>
      api.modelTrade({
        symbol: sym,
        strategy: chainStrategy,
        strike: selectedContract!.strike,
        expiration: selectedExpiration!,
        mark_price: mid!,
        contracts: modelContracts,
        avg_cost_basis: stockEntry?.avg_cost_basis ?? undefined,
      }),
    enabled: !!selectedContract && !!mid && !!selectedExpiration,
    retry: false,
  })

  // Set first expiration when loaded
  const firstExpiration = expirations.data?.[0]
  if (firstExpiration && !selectedExpiration) {
    setSelectedExpiration(firstExpiration)
  }

  // Clear selected contract when chain changes
  const onSelectExpiration = (exp: string) => {
    setSelectedExpiration(exp)
    setSelectedContract(null)
  }
  const onSelectStrategy = (s: Strategy) => {
    setChainStrategy(s)
    setSelectedContract(null)
  }

  const estimatedPnl = closedPositions.reduce(
    (sum, p) => sum + netPnl(p.premium_received, p.fees, p.close_cost),
    0,
  )

  return (
    <AppShell>
      <div className="space-y-5 max-w-5xl">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Link to="/stocks" className="text-sm text-gray-500 hover:text-gray-300 transition-colors">
              ← Stocks
            </Link>
            <span className="text-gray-700">/</span>
            <h1 className="text-xl font-semibold font-mono">{sym}</h1>
            {stockEntry && stockEntry.avg_cost_basis && (
              <span className="text-sm text-gray-500">
                {parseFloat(stockEntry.shares_owned).toLocaleString()} shares @{' '}
                {usd(stockEntry.avg_cost_basis)} avg
              </span>
            )}
          </div>
          <button
            onClick={() => {
              setPrefillSource('header')
              setIsLogModalOpen(true)
            }}
            className="px-3 py-1.5 rounded bg-blue-600 hover:bg-blue-500 text-xs font-semibold text-white transition-colors"
          >
            + Log Position
          </button>
        </div>

        {/* Quote panel */}
        {quote.data ? (
          <QuotePanel quote={quote.data} />
        ) : quote.isError ? (
          <div className="rounded-md bg-red-950/40 border border-red-800 px-4 py-3 text-sm text-red-300">
            Market data unavailable for {sym}.
          </div>
        ) : (
          <div className="h-20 rounded-lg bg-gray-900 border border-gray-800 animate-pulse" />
        )}

        {/* Price history chart */}
        <div className="rounded-lg bg-gray-900 border border-gray-800 px-4 py-4 space-y-3">
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">
              Price History
              {openPositions.length > 0 && (
                <span className="ml-2 normal-case text-gray-600">
                  — {openPositions.length} strike line{openPositions.length !== 1 ? 's' : ''} overlaid
                </span>
              )}
            </p>
            <div className="flex gap-1">
              {PERIODS.map((p) => (
                <button
                  key={p.value}
                  onClick={() => setPeriod(p.value)}
                  className={`px-2.5 py-1 rounded text-xs font-medium transition-colors ${
                    period === p.value
                      ? 'bg-blue-600 text-white'
                      : 'text-gray-400 hover:text-white hover:bg-gray-800'
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>
          </div>
          {history.data && history.data.length > 0 ? (
            <CandlestickChart
              candles={history.data}
              strikeLines={strikeLines}
              height={300}
            />
          ) : (
            <div className="h-[300px] rounded bg-gray-800/50 animate-pulse" />
          )}
        </div>

        {/* Options chain explorer */}
        <div className="rounded-lg bg-gray-900 border border-gray-800 px-4 py-4 space-y-4">
          <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">
            Options Chain Explorer
          </p>

          {/* Controls */}
          <div className="flex flex-wrap gap-3">
            {/* Strategy toggle */}
            <div className="flex rounded overflow-hidden border border-gray-700">
              {(['COVERED_CALL', 'CASH_SECURED_PUT'] as Strategy[]).map((s) => (
                <button
                  key={s}
                  onClick={() => onSelectStrategy(s)}
                  className={`px-3 py-1.5 text-xs font-medium transition-colors ${
                    chainStrategy === s
                      ? 'bg-blue-600 text-white'
                      : 'bg-gray-800 text-gray-400 hover:text-white'
                  }`}
                >
                  {s === 'COVERED_CALL' ? 'Covered Call' : 'Cash-Secured Put'}
                </button>
              ))}
            </div>

            {/* Expiration picker */}
            {expirations.data && expirations.data.length > 0 && (
              <select
                value={selectedExpiration ?? ''}
                onChange={(e) => onSelectExpiration(e.target.value)}
                className="rounded border border-gray-700 bg-gray-800 text-sm text-gray-200 px-3 py-1.5"
              >
                {expirations.data.map((exp) => (
                  <option key={exp} value={exp}>
                    {exp} ({dte(exp)}d)
                  </option>
                ))}
              </select>
            )}
          </div>

          {/* Chain table */}
          {chain.data ? (
            <ChainTable
              chain={chain.data}
              strategy={chainStrategy}
              selectedStrike={selectedContract?.strike ?? null}
              onSelectStrike={(c) => {
                setSelectedContract(c)
                setModelContracts(1)
              }}
            />
          ) : chain.isError ? (
            <p className="text-sm text-red-400">Could not load option chain.</p>
          ) : selectedExpiration ? (
            <div className="h-40 rounded bg-gray-800/50 animate-pulse" />
          ) : (
            <p className="text-sm text-gray-600">Select an expiration date above.</p>
          )}
        </div>

        {/* Trade modeler */}
        {tradeModel.data && (
          <TradeModeler
            model={tradeModel.data}
            contracts={modelContracts}
            onContractsChange={setModelContracts}
            onLogPosition={() => {
              setPrefillSource('model')
              setIsLogModalOpen(true)
            }}
          />
        )}

        {/* Position history for this symbol */}
        {closedPositions.length > 0 && (
          <div className="space-y-2">
            <div className="flex items-baseline gap-3">
              <h2 className="text-xs font-medium text-gray-500 uppercase tracking-wide">
                Position History — {sym}
              </h2>
              <span
                className={`text-sm font-medium ${estimatedPnl >= 0 ? 'text-green-400' : 'text-red-400'}`}
              >
                Est. total P&L: {usd(estimatedPnl)}
              </span>
            </div>
            <div className="rounded-lg bg-gray-900 border border-gray-800 overflow-hidden">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-800">
                    {['Type', 'Strike', 'Expiration', 'Premium', 'Status', 'Est. P&L'].map(
                      (h) => (
                        <th
                          key={h}
                          className="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wide"
                        >
                          {h}
                        </th>
                      ),
                    )}
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-800">
                  {closedPositions.map((p) => {
                    const pnl = netPnl(p.premium_received, p.fees, p.close_cost)
                    return (
                      <tr key={p.id} className="hover:bg-gray-800/40 transition-colors">
                        <td className="px-3 py-2">
                          <span
                            className={`inline-flex px-1.5 py-0.5 rounded text-xs font-medium ${
                              p.strategy === 'COVERED_CALL'
                                ? 'bg-blue-900/50 text-blue-300'
                                : 'bg-purple-900/50 text-purple-300'
                            }`}
                          >
                            {p.strategy === 'COVERED_CALL' ? 'CC' : 'CSP'}
                          </span>
                        </td>
                        <td className="px-3 py-2 tabular-nums font-mono">
                          {usd(p.strike, 0)}
                        </td>
                        <td className="px-3 py-2 text-gray-400 text-xs tabular-nums">
                          {p.expiration}
                        </td>
                        <td className="px-3 py-2 tabular-nums">{usd(p.premium_received)}</td>
                        <td className="px-3 py-2 text-xs text-gray-500">
                          {p.status.replace(/_/g, ' ').toLowerCase()}
                        </td>
                        <td
                          className={`px-3 py-2 tabular-nums font-medium ${
                            pnl >= 0 ? 'text-green-400' : 'text-red-400'
                          }`}
                        >
                          {usd(pnl)}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      <LogPositionModal
        isOpen={isLogModalOpen}
        onClose={() => setIsLogModalOpen(false)}
        prefilledData={
          prefillSource === 'model' && tradeModel.data
            ? {
                symbol: tradeModel.data.symbol,
                strategy: tradeModel.data.strategy,
                strike: tradeModel.data.strike,
                expiration: tradeModel.data.expiration,
                contracts: modelContracts,
                premium_received: tradeModel.data.total_premium,
              }
            : {
                symbol: sym,
              }
        }
      />
    </AppShell>
  )
}
