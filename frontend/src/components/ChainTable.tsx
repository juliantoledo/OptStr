import type { OptionChain, OptionContract, Strategy } from '../lib/types'
import { usd } from '../lib/fmt'

interface Props {
  chain: OptionChain
  strategy: Strategy
  selectedStrike: string | null
  onSelectStrike: (contract: OptionContract) => void
}

function mid(contract: OptionContract): string | null {
  if (contract.bid != null && contract.ask != null) {
    return ((parseFloat(contract.bid) + parseFloat(contract.ask)) / 2).toFixed(2)
  }
  return contract.last_price
}

export default function ChainTable({ chain, strategy, selectedStrike, onSelectStrike }: Props) {
  const contracts = strategy === 'COVERED_CALL' ? chain.calls : chain.puts

  if (contracts.length === 0) {
    return <p className="text-sm text-gray-500 py-4">No contracts available.</p>
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-gray-800">
            <th className="px-3 py-2 text-left text-xs font-medium text-gray-500 uppercase tracking-wide">
              Strike
            </th>
            <th className="px-3 py-2 text-right text-xs font-medium text-gray-500 uppercase tracking-wide">
              Bid
            </th>
            <th className="px-3 py-2 text-right text-xs font-medium text-gray-500 uppercase tracking-wide">
              Ask
            </th>
            <th className="px-3 py-2 text-right text-xs font-medium text-gray-500 uppercase tracking-wide">
              Mid
            </th>
            <th className="px-3 py-2 text-right text-xs font-medium text-gray-500 uppercase tracking-wide">
              IV
            </th>
            <th className="px-3 py-2 text-right text-xs font-medium text-gray-500 uppercase tracking-wide">
              Delta
            </th>
            <th className="px-3 py-2 text-right text-xs font-medium text-gray-500 uppercase tracking-wide">
              OI
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-800/50">
          {contracts.map((c) => {
            const isSelected = selectedStrike === c.strike
            const midVal = mid(c)
            return (
              <tr
                key={c.strike}
                onClick={() => midVal && onSelectStrike(c)}
                className={`transition-colors ${
                  midVal ? 'cursor-pointer hover:bg-gray-800/60' : 'opacity-40'
                } ${isSelected ? 'bg-blue-900/40 hover:bg-blue-900/50' : ''} ${
                  c.in_the_money ? 'text-yellow-300' : 'text-gray-200'
                }`}
              >
                <td className="px-3 py-2 font-mono font-medium tabular-nums">
                  {usd(c.strike, 0)}
                  {c.in_the_money && (
                    <span className="ml-1.5 text-xs text-yellow-500">ITM</span>
                  )}
                </td>
                <td className="px-3 py-2 text-right tabular-nums text-gray-400">
                  {c.bid != null ? usd(c.bid, 2) : '—'}
                </td>
                <td className="px-3 py-2 text-right tabular-nums text-gray-400">
                  {c.ask != null ? usd(c.ask, 2) : '—'}
                </td>
                <td className="px-3 py-2 text-right tabular-nums font-medium">
                  {midVal != null ? usd(midVal, 2) : '—'}
                </td>
                <td className="px-3 py-2 text-right tabular-nums text-gray-400">
                  {c.implied_volatility != null
                    ? `${(c.implied_volatility * 100).toFixed(1)}%`
                    : '—'}
                </td>
                <td className="px-3 py-2 text-right tabular-nums text-gray-400">
                  {c.delta != null ? c.delta.toFixed(2) : '—'}
                </td>
                <td className="px-3 py-2 text-right tabular-nums text-gray-500">
                  {c.open_interest?.toLocaleString() ?? '—'}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
