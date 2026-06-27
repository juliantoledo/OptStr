import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'
import type { UpcomingPosition } from '../lib/types'
import { usd } from '../lib/fmt'

function PositionRow({ pos }: { pos: UpcomingPosition }) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2 border-b border-gray-800 last:border-0">
      <span className="font-mono text-sm font-semibold text-white w-16 shrink-0">{pos.symbol}</span>
      <span className={`inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium ${
        pos.strategy === 'COVERED_CALL'
          ? 'bg-blue-900/50 text-blue-300'
          : 'bg-purple-900/50 text-purple-300'
      }`}>
        {pos.strategy === 'COVERED_CALL' ? 'CC' : 'CSP'}
      </span>
      <span className="text-xs text-gray-400">
        Strike {usd(pos.strike, 0)} · {pos.contracts}×
      </span>
      <span className="text-xs text-gray-400">{pos.expiration}</span>
      <span className={`ml-auto text-xs font-medium tabular-nums ${pos.dte <= 3 ? 'text-red-400' : pos.dte <= 7 ? 'text-orange-400' : 'text-yellow-400'}`}>
        {pos.dte}d
      </span>
      {pos.needs_review && (
        <span className="text-xs bg-orange-900/40 text-orange-300 px-1.5 py-0.5 rounded">
          Review
        </span>
      )}
    </div>
  )
}

export default function UpcomingExpirationsCard() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['upcoming-expirations'],
    queryFn: () => api.upcomingExpirations(30),
    staleTime: 60_000,
  })

  const soonCount = data?.expires_soon.length ?? 0
  const laterCount = data?.expires_later.length ?? 0
  const total = soonCount + laterCount

  if (isLoading) {
    return (
      <div className="rounded-lg bg-gray-900 border border-gray-800 p-4 animate-pulse">
        <div className="h-4 bg-gray-800 rounded w-40 mb-3" />
        <div className="space-y-2">
          {[0, 1, 2].map((i) => <div key={i} className="h-3 bg-gray-800 rounded" />)}
        </div>
      </div>
    )
  }

  if (isError) return null

  if (total === 0) {
    return (
      <div className="rounded-lg bg-gray-900 border border-gray-800 p-4">
        <h3 className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-2">
          Upcoming Expirations
        </h3>
        <p className="text-xs text-gray-500">No positions expiring in the next 30 days.</p>
      </div>
    )
  }

  return (
    <div className="rounded-lg bg-gray-900 border border-gray-800 p-4 space-y-4">
      <h3 className="text-xs font-medium text-gray-400 uppercase tracking-wide">
        Upcoming Expirations
      </h3>

      {soonCount > 0 && (
        <div>
          <p className="text-xs text-red-400 font-medium mb-1.5">
            Expiring within 7 days ({soonCount})
          </p>
          <div>
            {data!.expires_soon.map((pos) => (
              <PositionRow key={pos.id} pos={pos} />
            ))}
          </div>
        </div>
      )}

      {laterCount > 0 && (
        <div>
          <p className="text-xs text-yellow-400 font-medium mb-1.5">
            Expiring in 8–30 days ({laterCount})
          </p>
          <div>
            {data!.expires_later.map((pos) => (
              <PositionRow key={pos.id} pos={pos} />
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
