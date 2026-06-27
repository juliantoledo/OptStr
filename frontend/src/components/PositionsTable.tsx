import { useState } from 'react'
import { dte, usd } from '../lib/fmt'
import type { OptionPosition, Strategy } from '../lib/types'

type SortKey = 'dte' | 'symbol' | 'strike' | 'premium' | 'contracts'
type SortDir = 'asc' | 'desc'

interface Props {
  positions: OptionPosition[]
  /** When provided, only positions matching this strategy are shown. */
  filterStrategy?: Strategy
}

function dteBadge(days: number) {
  if (days < 0) return 'text-gray-500'
  if (days <= 7) return 'text-red-400 font-semibold'
  if (days <= 21) return 'text-yellow-400'
  return 'text-gray-300'
}

function rowBg(days: number) {
  if (days < 0) return 'opacity-50'
  if (days <= 7) return 'bg-red-950/30'
  return ''
}

function SortIcon({ active, dir }: { active: boolean; dir: SortDir }) {
  if (!active) return <span className="ml-1 text-gray-600">↕</span>
  return <span className="ml-1 text-blue-400">{dir === 'asc' ? '↑' : '↓'}</span>
}

export default function PositionsTable({ positions, filterStrategy }: Props) {
  const [sortKey, setSortKey] = useState<SortKey>('dte')
  const [sortDir, setSortDir] = useState<SortDir>('asc')

  const visible = filterStrategy
    ? positions.filter((p) => p.strategy === filterStrategy)
    : positions

  function toggleSort(key: SortKey) {
    if (sortKey === key) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortKey(key)
      setSortDir('asc')
    }
  }

  const sorted = [...visible].sort((a, b) => {
    let diff = 0
    switch (sortKey) {
      case 'dte':
        diff = dte(a.expiration) - dte(b.expiration)
        break
      case 'symbol':
        diff = a.symbol.localeCompare(b.symbol)
        break
      case 'strike':
        diff = parseFloat(a.strike) - parseFloat(b.strike)
        break
      case 'premium':
        diff = parseFloat(a.premium_received) - parseFloat(b.premium_received)
        break
      case 'contracts':
        diff = a.contracts - b.contracts
        break
    }
    return sortDir === 'asc' ? diff : -diff
  })

  function Th({ label, k }: { label: string; k: SortKey }) {
    return (
      <th
        className="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wide
                   cursor-pointer select-none hover:text-gray-300 transition-colors whitespace-nowrap"
        onClick={() => toggleSort(k)}
      >
        {label}
        <SortIcon active={sortKey === k} dir={sortDir} />
      </th>
    )
  }

  if (sorted.length === 0) {
    return (
      <div className="rounded-lg bg-gray-900 border border-gray-800 px-4 py-10 text-center">
        <p className="text-sm text-gray-500">No open positions.</p>
      </div>
    )
  }

  return (
    <div className="rounded-lg bg-gray-900 border border-gray-800 overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-gray-800">
            <tr>
              <Th label="Symbol" k="symbol" />
              <th className="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">
                Strategy
              </th>
              <Th label="Strike" k="strike" />
              <Th label="Contracts" k="contracts" />
              <Th label="Premium" k="premium" />
              <Th label="DTE" k="dte" />
              <th className="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">
                Expiration
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-800">
            {sorted.map((pos) => {
              const days = dte(pos.expiration)
              return (
                <tr key={pos.id} className={`hover:bg-gray-800/50 transition-colors ${rowBg(days)}`}>
                  <td className="px-3 py-2.5 font-mono font-medium text-white">{pos.symbol}</td>
                  <td className="px-3 py-2.5">
                    <span
                      className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${
                        pos.strategy === 'COVERED_CALL'
                          ? 'bg-blue-900/50 text-blue-300'
                          : 'bg-purple-900/50 text-purple-300'
                      }`}
                    >
                      {pos.strategy === 'COVERED_CALL' ? 'CC' : 'CSP'}
                    </span>
                  </td>
                  <td className="px-3 py-2.5 tabular-nums text-gray-200">
                    {usd(pos.strike, 0)}
                  </td>
                  <td className="px-3 py-2.5 tabular-nums text-gray-200 text-center">
                    {pos.contracts}
                  </td>
                  <td className="px-3 py-2.5 tabular-nums text-gray-200">
                    {usd(pos.premium_received)}
                  </td>
                  <td className={`px-3 py-2.5 tabular-nums ${dteBadge(days)}`}>
                    {days}d
                  </td>
                  <td className="px-3 py-2.5 text-gray-400 text-xs tabular-nums">
                    {pos.expiration}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
