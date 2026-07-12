import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import AppShell from '../components/AppShell'
import LogPositionModal from '../components/LogPositionModal'
import NeedsReviewPanel from '../components/NeedsReviewPanel'
import PositionsTable from '../components/PositionsTable'
import { api } from '../lib/api'

export default function PositionsPage() {
  const [isLogModalOpen, setIsLogModalOpen] = useState(false)

  const { data = [], isError } = useQuery({
    queryKey: ['positions'],
    queryFn: api.positions,
  })

  const needsReview = data.filter((p) => p.status === 'NEEDS_REVIEW')
  const open = data.filter((p) => p.status === 'OPEN')

  return (
    <AppShell>
      <div className="space-y-6 max-w-6xl">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-semibold">All Positions</h1>
            <p className="text-sm text-gray-500 mt-0.5">
              {open.length} open · {needsReview.length > 0 && `${needsReview.length} need review`}
            </p>
          </div>
          <button
            onClick={() => setIsLogModalOpen(true)}
            className="px-3 py-1.5 rounded bg-blue-600 hover:bg-blue-500 text-xs font-semibold text-white transition-colors"
          >
            + Log Position
          </button>
        </div>

        {isError && (
          <div className="rounded-md bg-red-950/40 border border-red-800 px-4 py-3 text-sm text-red-300">
            Could not load positions.
          </div>
        )}

        {needsReview.length > 0 && (
          <NeedsReviewPanel positions={needsReview} />
        )}

        <div>
          <h2 className="text-sm font-medium text-gray-400 uppercase tracking-wide mb-3">
            Open Positions
          </h2>
          <PositionsTable positions={open} />
        </div>
      </div>

      <LogPositionModal
        isOpen={isLogModalOpen}
        onClose={() => setIsLogModalOpen(false)}
      />
    </AppShell>
  )
}
