import { usd } from '../lib/fmt'
import type { Quote } from '../lib/types'

interface Props {
  quote: Quote
}

export default function QuotePanel({ quote }: Props) {
  const price = parseFloat(quote.price)
  const prev = parseFloat(quote.prev_close ?? '0')
  const change = prev > 0 ? price - prev : 0
  const changePct = prev > 0 ? (change / prev) * 100 : 0
  const isUp = change >= 0

  return (
    <div className="rounded-lg bg-gray-900 border border-gray-800 px-4 py-4">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="text-3xl font-semibold tabular-nums">{usd(quote.price)}</span>
        {prev > 0 && (
          <span className={`text-sm font-medium ${isUp ? 'text-green-400' : 'text-red-400'}`}>
            {isUp ? '+' : ''}
            {usd(change)} ({changePct >= 0 ? '+' : ''}
            {changePct.toFixed(2)}%)
          </span>
        )}
        {quote.delayed && (
          <span className="text-xs text-gray-600 ml-auto">Delayed data</span>
        )}
      </div>

      <div className="mt-3 grid grid-cols-2 sm:grid-cols-4 gap-x-6 gap-y-1 text-xs">
        {quote.open && (
          <div>
            <span className="text-gray-500">Open </span>
            <span className="text-gray-300 tabular-nums">{usd(quote.open)}</span>
          </div>
        )}
        {quote.high && (
          <div>
            <span className="text-gray-500">High </span>
            <span className="text-gray-300 tabular-nums">{usd(quote.high)}</span>
          </div>
        )}
        {quote.low && (
          <div>
            <span className="text-gray-500">Low </span>
            <span className="text-gray-300 tabular-nums">{usd(quote.low)}</span>
          </div>
        )}
        {quote.prev_close && (
          <div>
            <span className="text-gray-500">Prev </span>
            <span className="text-gray-300 tabular-nums">{usd(quote.prev_close)}</span>
          </div>
        )}
        {quote.volume != null && (
          <div>
            <span className="text-gray-500">Volume </span>
            <span className="text-gray-300 tabular-nums">
              {quote.volume.toLocaleString()}
            </span>
          </div>
        )}
      </div>
    </div>
  )
}
