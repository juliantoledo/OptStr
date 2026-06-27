import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import AppShell from '../components/AppShell'
import { api } from '../lib/api'
import { usd } from '../lib/fmt'

export default function StocksPage() {
  const stocks = useQuery({ queryKey: ['stocks'], queryFn: api.stocks })
  const positions = useQuery({ queryKey: ['positions'], queryFn: api.positions })

  // All unique symbols from open positions that aren't in the stocks table
  const stockSymbols = new Set((stocks.data ?? []).map((s) => s.symbol))
  const positionSymbols = [
    ...new Set(
      (positions.data ?? [])
        .filter((p) => p.status === 'OPEN' && !stockSymbols.has(p.symbol))
        .map((p) => p.symbol),
    ),
  ]

  const isLoading = stocks.isLoading || positions.isLoading

  return (
    <AppShell>
      <div className="space-y-6 max-w-4xl">
        <div>
          <h1 className="text-xl font-semibold">Stocks</h1>
          <p className="text-sm text-gray-500 mt-0.5">Your holdings and tracked symbols</p>
        </div>

        {/* Holdings */}
        {stocks.data && stocks.data.length > 0 && (
          <section>
            <h2 className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-3">
              Holdings
            </h2>
            <div className="rounded-lg bg-gray-900 border border-gray-800 divide-y divide-gray-800">
              {stocks.data.map((s) => (
                <Link
                  key={s.id}
                  to={`/stocks/${s.symbol}`}
                  className="flex items-center justify-between px-4 py-3 hover:bg-gray-800/50 transition-colors"
                >
                  <div>
                    <span className="font-mono font-semibold text-white">{s.symbol}</span>
                    {s.shares_owned && parseFloat(s.shares_owned) > 0 && (
                      <span className="ml-3 text-sm text-gray-400">
                        {parseFloat(s.shares_owned).toLocaleString()} shares
                      </span>
                    )}
                  </div>
                  <div className="text-right">
                    {s.avg_cost_basis && (
                      <span className="text-sm text-gray-400">
                        avg {usd(s.avg_cost_basis)}
                      </span>
                    )}
                    <span className="ml-4 text-xs text-blue-400">View →</span>
                  </div>
                </Link>
              ))}
            </div>
          </section>
        )}

        {/* Symbols from positions (no stock entry) */}
        {positionSymbols.length > 0 && (
          <section>
            <h2 className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-3">
              From Open Positions
            </h2>
            <div className="rounded-lg bg-gray-900 border border-gray-800 divide-y divide-gray-800">
              {positionSymbols.map((sym) => (
                <Link
                  key={sym}
                  to={`/stocks/${sym}`}
                  className="flex items-center justify-between px-4 py-3 hover:bg-gray-800/50 transition-colors"
                >
                  <span className="font-mono font-semibold text-white">{sym}</span>
                  <span className="text-xs text-blue-400">View →</span>
                </Link>
              ))}
            </div>
          </section>
        )}

        {!isLoading && stocks.data?.length === 0 && positionSymbols.length === 0 && (
          <div className="rounded-lg bg-gray-900 border border-gray-800 px-4 py-10 text-center">
            <p className="text-sm text-gray-500">No stocks yet.</p>
            <p className="text-xs text-gray-600 mt-1">
              Add a stock holding or open a position to see stocks here.
            </p>
          </div>
        )}
      </div>
    </AppShell>
  )
}
