import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../lib/api'
import type { OptionPosition } from '../lib/types'
import { usd } from '../lib/fmt'

interface Props {
  positions: OptionPosition[]
}

type Action = 'expired' | 'assigned' | 'closed' | null

interface ActionState {
  posId: number
  action: Action
  closeDate: string
  avgCostBasis: string
  closeCost: string
  fees: string
}

function defaultState(pos: OptionPosition): ActionState {
  return {
    posId: pos.id,
    action: null,
    closeDate: pos.expiration,
    avgCostBasis: '',
    closeCost: '0.00',
    fees: '0.00',
  }
}

export default function NeedsReviewPanel({ positions }: Props) {
  const qc = useQueryClient()
  const [states, setStates] = useState<Record<number, ActionState>>(
    () => Object.fromEntries(positions.map((p) => [p.id, defaultState(p)]))
  )
  const [errors, setErrors] = useState<Record<number, string>>({})

  const mutation = useMutation({
    mutationFn: async (posId: number) => {
      const s = states[posId]
      if (s.action === 'expired') {
        return api.expirePosition(posId, s.closeDate)
      }
      if (s.action === 'assigned') {
        return api.assignPosition(posId, s.closeDate, s.avgCostBasis || undefined)
      }
      if (s.action === 'closed') {
        return api.closePosition(posId, s.closeCost, s.fees, s.closeDate)
      }
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['positions'] })
      qc.invalidateQueries({ queryKey: ['upcoming-expirations'] })
      qc.invalidateQueries({ queryKey: ['kpis'] })
    },
    onError: (err: Error, posId: number) => {
      setErrors((prev) => ({ ...prev, [posId]: err.message }))
    },
  })

  function patch(posId: number, patch: Partial<ActionState>) {
    setStates((prev) => ({ ...prev, [posId]: { ...prev[posId], ...patch } }))
    setErrors((prev) => { const next = { ...prev }; delete next[posId]; return next })
  }

  if (positions.length === 0) return null

  return (
    <div className="space-y-3">
      <h2 className="text-sm font-medium text-orange-400 uppercase tracking-wide flex items-center gap-2">
        <span>&#9888;</span> Needs Review ({positions.length})
      </h2>
      <p className="text-xs text-gray-500">
        These positions have passed their expiration date. Confirm the outcome to update your ledger.
      </p>

      {positions.map((pos) => {
        const s = states[pos.id] ?? defaultState(pos)
        const busy = mutation.isPending && mutation.variables === pos.id

        return (
          <div
            key={pos.id}
            className="rounded-lg bg-orange-950/20 border border-orange-800/50 p-4 space-y-3"
          >
            {/* Position header */}
            <div className="flex flex-wrap items-center gap-3">
              <span className="font-mono font-semibold text-white text-sm">{pos.symbol}</span>
              <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-medium ${
                pos.strategy === 'COVERED_CALL'
                  ? 'bg-blue-900/50 text-blue-300'
                  : 'bg-purple-900/50 text-purple-300'
              }`}>
                {pos.strategy === 'COVERED_CALL' ? 'CC' : 'CSP'}
              </span>
              <span className="text-xs text-gray-400">
                Strike {usd(pos.strike, 0)} · {pos.contracts} contract{pos.contracts !== 1 ? 's' : ''}
              </span>
              <span className="text-xs text-gray-400">Expired {pos.expiration}</span>
              <span className="ml-auto text-xs bg-orange-900/40 text-orange-300 px-2 py-0.5 rounded">
                Needs Review
              </span>
            </div>

            {/* Action buttons */}
            {s.action === null && (
              <div className="flex flex-wrap gap-2">
                <button
                  onClick={() => patch(pos.id, { action: 'expired' })}
                  className="px-3 py-1.5 rounded-md bg-gray-700 hover:bg-gray-600 text-xs text-gray-200
                             font-medium transition-colors"
                >
                  Expired worthless
                </button>
                <button
                  onClick={() => patch(pos.id, { action: 'assigned' })}
                  className="px-3 py-1.5 rounded-md bg-yellow-900/60 hover:bg-yellow-800/60 text-xs
                             text-yellow-200 font-medium transition-colors"
                >
                  Assigned
                </button>
                <button
                  onClick={() => patch(pos.id, { action: 'closed' })}
                  className="px-3 py-1.5 rounded-md bg-red-900/60 hover:bg-red-800/60 text-xs
                             text-red-200 font-medium transition-colors"
                >
                  Bought to close
                </button>
              </div>
            )}

            {/* Expired form */}
            {s.action === 'expired' && (
              <div className="flex flex-wrap items-end gap-3">
                <div className="space-y-1">
                  <label className="text-xs text-gray-400">Close date</label>
                  <input
                    type="date"
                    value={s.closeDate}
                    onChange={(e) => patch(pos.id, { closeDate: e.target.value })}
                    className="rounded bg-gray-800 border border-gray-700 px-2 py-1 text-xs text-gray-100"
                  />
                </div>
                <ConfirmButtons
                  busy={busy}
                  onConfirm={() => mutation.mutate(pos.id)}
                  onCancel={() => patch(pos.id, { action: null })}
                />
              </div>
            )}

            {/* Assigned form */}
            {s.action === 'assigned' && (
              <div className="flex flex-wrap items-end gap-3">
                <div className="space-y-1">
                  <label className="text-xs text-gray-400">Close date</label>
                  <input
                    type="date"
                    value={s.closeDate}
                    onChange={(e) => patch(pos.id, { closeDate: e.target.value })}
                    className="rounded bg-gray-800 border border-gray-700 px-2 py-1 text-xs text-gray-100"
                  />
                </div>
                {pos.strategy === 'COVERED_CALL' && (
                  <div className="space-y-1">
                    <label className="text-xs text-gray-400">Avg cost basis (required)</label>
                    <input
                      type="number"
                      step="0.01"
                      placeholder="e.g. 145.00"
                      value={s.avgCostBasis}
                      onChange={(e) => patch(pos.id, { avgCostBasis: e.target.value })}
                      className="w-32 rounded bg-gray-800 border border-gray-700 px-2 py-1 text-xs text-gray-100"
                    />
                  </div>
                )}
                <ConfirmButtons
                  busy={busy}
                  disabled={pos.strategy === 'COVERED_CALL' && !s.avgCostBasis}
                  onConfirm={() => mutation.mutate(pos.id)}
                  onCancel={() => patch(pos.id, { action: null })}
                />
              </div>
            )}

            {/* Closed form */}
            {s.action === 'closed' && (
              <div className="flex flex-wrap items-end gap-3">
                <div className="space-y-1">
                  <label className="text-xs text-gray-400">Close cost ($)</label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    value={s.closeCost}
                    onChange={(e) => patch(pos.id, { closeCost: e.target.value })}
                    className="w-24 rounded bg-gray-800 border border-gray-700 px-2 py-1 text-xs text-gray-100"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-xs text-gray-400">Fees ($)</label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    value={s.fees}
                    onChange={(e) => patch(pos.id, { fees: e.target.value })}
                    className="w-24 rounded bg-gray-800 border border-gray-700 px-2 py-1 text-xs text-gray-100"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-xs text-gray-400">Close date</label>
                  <input
                    type="date"
                    value={s.closeDate}
                    onChange={(e) => patch(pos.id, { closeDate: e.target.value })}
                    className="rounded bg-gray-800 border border-gray-700 px-2 py-1 text-xs text-gray-100"
                  />
                </div>
                <ConfirmButtons
                  busy={busy}
                  onConfirm={() => mutation.mutate(pos.id)}
                  onCancel={() => patch(pos.id, { action: null })}
                />
              </div>
            )}

            {errors[pos.id] && (
              <p className="text-xs text-red-400">{errors[pos.id]}</p>
            )}
          </div>
        )
      })}
    </div>
  )
}

function ConfirmButtons({
  busy,
  disabled = false,
  onConfirm,
  onCancel,
}: {
  busy: boolean
  disabled?: boolean
  onConfirm: () => void
  onCancel: () => void
}) {
  return (
    <div className="flex gap-2 items-end">
      <button
        onClick={onConfirm}
        disabled={busy || disabled}
        className="px-3 py-1.5 rounded-md bg-blue-600 hover:bg-blue-500 text-xs text-white
                   font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
      >
        {busy ? 'Saving…' : 'Confirm'}
      </button>
      <button
        onClick={onCancel}
        disabled={busy}
        className="px-3 py-1.5 rounded-md bg-gray-700 hover:bg-gray-600 text-xs text-gray-300
                   font-medium transition-colors"
      >
        Cancel
      </button>
    </div>
  )
}
