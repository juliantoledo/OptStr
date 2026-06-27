import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import AppShell from '../components/AppShell'
import { api } from '../lib/api'
import { usd } from '../lib/fmt'
import type { EntryType, Strategy } from '../lib/types'

const ENTRY_TYPES: EntryType[] = [
  'PREMIUM_IN',
  'BUYBACK_OUT',
  'FEE',
  'ASSIGNMENT',
  'DIVIDEND',
  'STOCK_PNL',
  'ADJUSTMENT',
]

const ENTRY_COLORS: Record<EntryType, string> = {
  PREMIUM_IN: 'text-green-400',
  BUYBACK_OUT: 'text-red-400',
  FEE: 'text-red-300',
  ASSIGNMENT: 'text-yellow-400',
  DIVIDEND: 'text-emerald-400',
  STOCK_PNL: 'text-blue-400',
  ADJUSTMENT: 'text-gray-400',
}

function signedAmount(amount: string, entryType: EntryType): number {
  const n = parseFloat(amount)
  if (entryType === 'BUYBACK_OUT' || entryType === 'FEE') return -n
  if (entryType === 'ASSIGNMENT') return 0
  return n
}

export default function LedgerPage() {
  const currentYear = new Date().getFullYear()
  const [year, setYear] = useState<number | undefined>(undefined)
  const [symbol, setSymbol] = useState('')
  const [entryType, setEntryType] = useState<EntryType | ''>('')
  const [strategy, setStrategy] = useState<Strategy | ''>('')

  const ledgerQ = useQuery({
    queryKey: ['ledger', year, symbol, entryType, strategy],
    queryFn: () =>
      api.ledger({
        year: year,
        symbol: symbol || undefined,
        entry_type: (entryType || undefined) as EntryType | undefined,
        strategy: (strategy || undefined) as Strategy | undefined,
      }),
  })

  const summaryQ = useQuery({
    queryKey: ['ledger-summary'],
    queryFn: api.ledgerSummary,
  })

  const entries = ledgerQ.data ?? []
  const summary = summaryQ.data ?? []

  // Filter-level realized P&L (only terminal positions, excluding ASSIGNMENT)
  const filteredRealized = entries.reduce((sum, e) => {
    const terminal =
      e.position_status === 'CLOSED_EXPIRED' ||
      e.position_status === 'CLOSED_BOUGHT_BACK' ||
      e.position_status === 'ASSIGNED'
    if (!terminal) return sum
    return sum + signedAmount(e.amount, e.entry_type)
  }, 0)

  // In-flight: premium and fees on still-open positions
  const filteredInFlight = entries.reduce((sum, e) => {
    if (e.position_status !== 'OPEN') return sum
    if (e.entry_type === 'PREMIUM_IN') return sum + parseFloat(e.amount)
    if (e.entry_type === 'FEE') return sum - parseFloat(e.amount)
    return sum
  }, 0)

  return (
    <AppShell>
      <div className="space-y-6 max-w-6xl">
        <h1 className="text-xl font-semibold">Ledger</h1>

        {/* Yearly summary cards */}
        {summary.length > 0 && (
          <div className="space-y-2">
            <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">
              Year-by-Year Summary
            </p>
            <div className="overflow-x-auto rounded-lg border border-gray-800">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-800 bg-gray-900">
                    {[
                      'Year',
                      'Realized P&L',
                      'Premium In',
                      'Buybacks',
                      'Fees',
                      'Stock P&L',
                      'Dividends',
                      'Adjustments',
                    ].map((h) => (
                      <th
                        key={h}
                        className="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wide"
                      >
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-800">
                  {summary.map((row) => {
                    const rpnl = parseFloat(row.realized_pnl)
                    return (
                      <tr
                        key={row.year}
                        className="hover:bg-gray-800/40 cursor-pointer transition-colors"
                        onClick={() => setYear(year === row.year ? undefined : row.year)}
                      >
                        <td className="px-3 py-2 font-mono tabular-nums font-medium">
                          {row.year}
                          {year === row.year && (
                            <span className="ml-2 text-xs text-blue-400">filtered</span>
                          )}
                        </td>
                        <td
                          className={`px-3 py-2 tabular-nums font-medium ${
                            rpnl >= 0 ? 'text-green-400' : 'text-red-400'
                          }`}
                        >
                          {usd(rpnl)}
                        </td>
                        <td className="px-3 py-2 tabular-nums text-green-400">
                          {usd(row.premium_in)}
                        </td>
                        <td className="px-3 py-2 tabular-nums text-red-400">
                          {usd(row.buybacks)}
                        </td>
                        <td className="px-3 py-2 tabular-nums text-red-300">
                          {usd(row.fees)}
                        </td>
                        <td className="px-3 py-2 tabular-nums text-blue-400">
                          {usd(row.stock_pnl)}
                        </td>
                        <td className="px-3 py-2 tabular-nums text-emerald-400">
                          {usd(row.dividends)}
                        </td>
                        <td className="px-3 py-2 tabular-nums text-gray-400">
                          {usd(row.adjustments)}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Filters + export */}
        <div className="flex flex-wrap items-end gap-3">
          {/* Year */}
          <div className="flex flex-col gap-1">
            <label className="text-xs text-gray-500">Year</label>
            <select
              value={year ?? ''}
              onChange={(e) => setYear(e.target.value ? Number(e.target.value) : undefined)}
              className="rounded border border-gray-700 bg-gray-800 text-sm text-gray-200 px-3 py-1.5"
            >
              <option value="">All years</option>
              {[currentYear, currentYear - 1, currentYear - 2].map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
          </div>

          {/* Symbol */}
          <div className="flex flex-col gap-1">
            <label className="text-xs text-gray-500">Symbol</label>
            <input
              type="text"
              value={symbol}
              placeholder="AAPL"
              onChange={(e) => setSymbol(e.target.value.toUpperCase())}
              className="w-24 rounded border border-gray-700 bg-gray-800 text-sm text-gray-200 px-3 py-1.5"
            />
          </div>

          {/* Entry type */}
          <div className="flex flex-col gap-1">
            <label className="text-xs text-gray-500">Entry type</label>
            <select
              value={entryType}
              onChange={(e) => setEntryType(e.target.value as EntryType | '')}
              className="rounded border border-gray-700 bg-gray-800 text-sm text-gray-200 px-3 py-1.5"
            >
              <option value="">All types</option>
              {ENTRY_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t.replace(/_/g, ' ')}
                </option>
              ))}
            </select>
          </div>

          {/* Strategy */}
          <div className="flex flex-col gap-1">
            <label className="text-xs text-gray-500">Strategy</label>
            <select
              value={strategy}
              onChange={(e) => setStrategy(e.target.value as Strategy | '')}
              className="rounded border border-gray-700 bg-gray-800 text-sm text-gray-200 px-3 py-1.5"
            >
              <option value="">All strategies</option>
              <option value="COVERED_CALL">Covered Call</option>
              <option value="CASH_SECURED_PUT">Cash-Secured Put</option>
            </select>
          </div>

          {/* Spacer */}
          <div className="flex-1" />

          {/* Export buttons */}
          <a
            href={api.ledgerExportUrl({ year, symbol: symbol || undefined, format: 'csv' })}
            className="rounded border border-gray-700 bg-gray-800 text-sm text-gray-300 px-3 py-1.5 hover:bg-gray-700 transition-colors"
          >
            Export CSV
          </a>
          <a
            href={api.ledgerExportUrl({ year, symbol: symbol || undefined, format: 'xlsx' })}
            className="rounded border border-gray-700 bg-gray-800 text-sm text-gray-300 px-3 py-1.5 hover:bg-gray-700 transition-colors"
          >
            Export Excel
          </a>
        </div>

        {/* P&L summary for current filter */}
        {entries.length > 0 && (
          <div className="flex gap-4">
            <div className="rounded-lg bg-gray-900 border border-gray-800 px-4 py-3">
              <p className="text-xs text-gray-500 uppercase tracking-wide">Realized P&L</p>
              <p
                className={`text-lg font-semibold tabular-nums ${
                  filteredRealized >= 0 ? 'text-green-400' : 'text-red-400'
                }`}
              >
                {usd(filteredRealized)}
              </p>
              <p className="text-xs text-gray-600 mt-0.5">from closed positions</p>
            </div>
            <div className="rounded-lg bg-gray-900 border border-gray-800 px-4 py-3">
              <p className="text-xs text-gray-500 uppercase tracking-wide">In-Flight Premium</p>
              <p
                className={`text-lg font-semibold tabular-nums ${
                  filteredInFlight >= 0 ? 'text-blue-400' : 'text-red-400'
                }`}
              >
                {usd(filteredInFlight)}
              </p>
              <p className="text-xs text-gray-600 mt-0.5">open positions, net of fees</p>
            </div>
            <div className="rounded-lg bg-gray-900 border border-gray-800 px-4 py-3">
              <p className="text-xs text-gray-500 uppercase tracking-wide">Entries</p>
              <p className="text-lg font-semibold tabular-nums text-gray-200">
                {entries.length}
              </p>
              <p className="text-xs text-gray-600 mt-0.5">matching current filters</p>
            </div>
          </div>
        )}

        {/* Ledger table */}
        <div className="rounded-lg bg-gray-900 border border-gray-800 overflow-hidden">
          {ledgerQ.isLoading ? (
            <div className="h-40 animate-pulse bg-gray-800/50" />
          ) : entries.length === 0 ? (
            <div className="py-12 text-center text-sm text-gray-600">No ledger entries.</div>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-gray-800">
                  {['Date', 'Type', 'Symbol', 'Strategy', 'Amount', 'Status', 'Memo'].map(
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
                {entries.map((e) => {
                  const signed = signedAmount(e.amount, e.entry_type)
                  return (
                    <tr key={e.id} className="hover:bg-gray-800/40 transition-colors">
                      <td className="px-3 py-2 tabular-nums text-gray-400 text-xs">
                        {e.occurred_on}
                      </td>
                      <td className="px-3 py-2">
                        <span
                          className={`text-xs font-medium ${ENTRY_COLORS[e.entry_type]}`}
                        >
                          {e.entry_type.replace(/_/g, ' ')}
                        </span>
                      </td>
                      <td className="px-3 py-2 font-mono text-xs">
                        {e.symbol ?? '—'}
                      </td>
                      <td className="px-3 py-2 text-xs text-gray-500">
                        {e.strategy
                          ? e.strategy === 'COVERED_CALL'
                            ? 'CC'
                            : 'CSP'
                          : '—'}
                      </td>
                      <td
                        className={`px-3 py-2 tabular-nums font-medium ${
                          e.entry_type === 'ASSIGNMENT'
                            ? 'text-gray-400'
                            : signed >= 0
                              ? 'text-green-400'
                              : 'text-red-400'
                        }`}
                      >
                        {e.entry_type === 'ASSIGNMENT'
                          ? usd(e.amount)
                          : (signed >= 0 ? '+' : '') + usd(signed)}
                      </td>
                      <td className="px-3 py-2 text-xs text-gray-500">
                        {e.position_status
                          ? e.position_status.replace(/_/g, ' ').toLowerCase()
                          : '—'}
                      </td>
                      <td className="px-3 py-2 text-xs text-gray-600 max-w-[160px] truncate">
                        {e.memo ?? ''}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </AppShell>
  )
}
