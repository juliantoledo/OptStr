import { useState, useEffect } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import type { Strategy, OptionPosition } from '../lib/types'

interface Props {
  isOpen: boolean
  onClose: () => void
  prefilledData?: {
    symbol?: string
    strategy?: Strategy
    strike?: string
    expiration?: string
    contracts?: number
    premium_received?: string
    open_date?: string
  }
  onSuccess?: (position: OptionPosition) => void
}

export default function LogPositionModal({ isOpen, onClose, prefilledData, onSuccess }: Props) {
  const qc = useQueryClient()

  // Fetch settings to auto-calculate default fees
  const settings = useQuery({
    queryKey: ['settings'],
    queryFn: api.settings,
    enabled: isOpen,
  })

  // Fetch stocks list to automatically link stock_id if available
  const stocks = useQuery({
    queryKey: ['stocks'],
    queryFn: api.stocks,
    enabled: isOpen,
  })

  // Form states
  const [symbol, setSymbol] = useState('')
  const [strategy, setStrategy] = useState<Strategy>('COVERED_CALL')
  const [strike, setStrike] = useState('')
  const [expiration, setExpiration] = useState('')
  const [openDate, setOpenDate] = useState(() => new Date().toISOString().split('T')[0])
  const [contracts, setContracts] = useState(1)
  const [premiumReceived, setPremiumReceived] = useState('')
  const [fees, setFees] = useState('0.00')
  const [notes, setNotes] = useState('')
  const [formError, setFormError] = useState<string | null>(null)

  // Sync prefilled data when modal opens or prefilledData changes
  useEffect(() => {
    if (isOpen) {
      setSymbol(prefilledData?.symbol?.toUpperCase() ?? '')
      setStrategy(prefilledData?.strategy ?? 'COVERED_CALL')
      setStrike(prefilledData?.strike ?? '')
      setExpiration(prefilledData?.expiration ?? '')
      setOpenDate(prefilledData?.open_date ?? new Date().toISOString().split('T')[0])
      setContracts(prefilledData?.contracts ?? 1)
      setPremiumReceived(prefilledData?.premium_received ?? '')
      setNotes('')
      setFormError(null)

      // Calculate default fee if available
      const defaultFeePerContract = settings.data?.default_fee_per_contract
      if (defaultFeePerContract) {
        const numContracts = prefilledData?.contracts ?? 1
        const calculatedFee = (numContracts * parseFloat(defaultFeePerContract)).toFixed(2)
        setFees(calculatedFee)
      } else {
        setFees('0.00')
      }
    }
  }, [isOpen, prefilledData, settings.data])

  // Recalculate fees when contracts count changes (only if default fee is set and fees weren't manually edited to a custom value)
  useEffect(() => {
    const defaultFeePerContract = settings.data?.default_fee_per_contract
    if (defaultFeePerContract) {
      const calculatedFee = (contracts * parseFloat(defaultFeePerContract)).toFixed(2)
      setFees(calculatedFee)
    }
  }, [contracts, settings.data])

  const mutation = useMutation({
    mutationFn: async () => {
      // Basic validations
      if (!symbol.trim()) throw new Error('Symbol is required')
      if (!strike || parseFloat(strike) <= 0) throw new Error('Strike must be a positive number')
      if (!expiration) throw new Error('Expiration date is required')
      if (!openDate) throw new Error('Open date is required')
      if (contracts < 1) throw new Error('Contracts must be at least 1')
      if (!premiumReceived || parseFloat(premiumReceived) < 0) throw new Error('Premium received is required and cannot be negative')
      if (parseFloat(fees) < 0) throw new Error('Fees cannot be negative')

      // Resolve stock_id if an existing stock entry matches the symbol
      const matchedStock = (stocks.data ?? []).find(
        (s) => s.symbol.toUpperCase() === symbol.trim().toUpperCase()
      )

      return api.createPosition({
        stock_id: matchedStock?.id ?? null,
        strategy,
        symbol: symbol.trim().toUpperCase(),
        contracts,
        strike,
        expiration,
        open_date: openDate,
        premium_received: premiumReceived,
        fees,
        notes: notes.trim() || undefined,
      })
    },
    onSuccess: (newPos) => {
      // Invalidate relevant queries to refresh the UI
      qc.invalidateQueries({ queryKey: ['positions'] })
      qc.invalidateQueries({ queryKey: ['stocks'] })
      qc.invalidateQueries({ queryKey: ['kpis'] })
      qc.invalidateQueries({ queryKey: ['monthly-income'] })
      qc.invalidateQueries({ queryKey: ['pnl-curve'] })
      qc.invalidateQueries({ queryKey: ['ledger'] })
      qc.invalidateQueries({ queryKey: ['ledger-summary'] })
      qc.invalidateQueries({ queryKey: ['upcoming-expirations'] })

      if (onSuccess) onSuccess(newPos)
      onClose()
    },
    onError: (err: Error) => {
      setFormError(err.message)
    },
  })

  if (!isOpen) return null

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    setFormError(null)
    mutation.mutate()
  }

  const busy = mutation.isPending

  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm z-50 flex items-center justify-center p-4 overflow-y-auto">
      <div 
        className="bg-gray-900 border border-gray-800 rounded-lg max-w-md w-full p-6 space-y-4 shadow-xl text-white relative animate-in fade-in zoom-in duration-150"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-center justify-between border-b border-gray-800 pb-3">
          <h2 className="text-lg font-semibold font-mono">Log Option Position</h2>
          <button 
            onClick={onClose}
            className="text-gray-400 hover:text-white transition-colors text-xl font-bold font-mono"
            disabled={busy}
          >
            &times;
          </button>
        </div>

        {/* Form */}
        <form onSubmit={handleSubmit} className="space-y-4">
          {formError && (
            <div className="rounded border border-red-800 bg-red-950/40 px-3 py-2 text-xs text-red-300">
              {formError}
            </div>
          )}

          {/* Symbol & Strategy */}
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <label className="text-xs text-gray-400 font-medium uppercase tracking-wider">Symbol</label>
              <input
                type="text"
                value={symbol}
                onChange={(e) => setSymbol(e.target.value.toUpperCase())}
                placeholder="AAPL"
                disabled={busy}
                className="w-full rounded border border-gray-700 bg-gray-800 text-sm text-gray-200 px-3 py-2 focus:outline-none focus:border-blue-500"
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs text-gray-400 font-medium uppercase tracking-wider">Strategy</label>
              <select
                value={strategy}
                onChange={(e) => setStrategy(e.target.value as Strategy)}
                disabled={busy}
                className="w-full rounded border border-gray-700 bg-gray-800 text-sm text-gray-200 px-3 py-2 focus:outline-none focus:border-blue-500"
              >
                <option value="COVERED_CALL">Covered Call (CC)</option>
                <option value="CASH_SECURED_PUT">Cash-Secured Put (CSP)</option>
              </select>
            </div>
          </div>

          {/* Strike & Expiration */}
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <label className="text-xs text-gray-400 font-medium uppercase tracking-wider">Strike Price ($)</label>
              <input
                type="number"
                step="0.01"
                min="0.01"
                value={strike}
                onChange={(e) => setStrike(e.target.value)}
                placeholder="150.00"
                disabled={busy}
                className="w-full rounded border border-gray-700 bg-gray-800 text-sm text-gray-200 px-3 py-2 focus:outline-none focus:border-blue-500 font-mono"
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs text-gray-400 font-medium uppercase tracking-wider">Expiration Date</label>
              <input
                type="date"
                value={expiration}
                onChange={(e) => setExpiration(e.target.value)}
                disabled={busy}
                className="w-full rounded border border-gray-700 bg-gray-800 text-sm text-gray-200 px-3 py-2 focus:outline-none focus:border-blue-500 font-mono"
              />
            </div>
          </div>

          {/* Open Date & Contracts */}
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <label className="text-xs text-gray-400 font-medium uppercase tracking-wider">Open Date</label>
              <input
                type="date"
                value={openDate}
                onChange={(e) => setOpenDate(e.target.value)}
                disabled={busy}
                className="w-full rounded border border-gray-700 bg-gray-800 text-sm text-gray-200 px-3 py-2 focus:outline-none focus:border-blue-500 font-mono"
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs text-gray-400 font-medium uppercase tracking-wider">Contracts</label>
              <input
                type="number"
                min="1"
                step="1"
                value={contracts}
                onChange={(e) => setContracts(Math.max(1, parseInt(e.target.value) || 1))}
                disabled={busy}
                className="w-full rounded border border-gray-700 bg-gray-800 text-sm text-gray-200 px-3 py-2 focus:outline-none focus:border-blue-500 font-mono"
              />
            </div>
          </div>

          {/* Premium & Fees */}
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <div className="flex justify-between items-baseline">
                <label className="text-xs text-gray-400 font-medium uppercase tracking-wider">Premium ($)</label>
                <span className="text-[10px] text-gray-500 font-medium">TOTAL BOOKED</span>
              </div>
              <input
                type="number"
                step="0.01"
                min="0.00"
                value={premiumReceived}
                onChange={(e) => setPremiumReceived(e.target.value)}
                placeholder="150.00"
                disabled={busy}
                className="w-full rounded border border-gray-700 bg-gray-800 text-sm text-gray-200 px-3 py-2 focus:outline-none focus:border-blue-500 font-mono"
              />
              <p className="text-[10px] text-gray-500 mt-0.5 leading-tight">
                Total received, e.g. $150.00 (not $1.50)
              </p>
            </div>
            <div className="space-y-1">
              <label className="text-xs text-gray-400 font-medium uppercase tracking-wider">Total Fees ($)</label>
              <input
                type="number"
                step="0.01"
                min="0.00"
                value={fees}
                onChange={(e) => setFees(e.target.value)}
                placeholder="0.00"
                disabled={busy}
                className="w-full rounded border border-gray-700 bg-gray-800 text-sm text-gray-200 px-3 py-2 focus:outline-none focus:border-blue-500 font-mono"
              />
            </div>
          </div>

          {/* Notes */}
          <div className="space-y-1">
            <label className="text-xs text-gray-400 font-medium uppercase tracking-wider">Notes (Optional)</label>
            <textarea
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="E.g., earnings play, rolled from previous..."
              disabled={busy}
              className="w-full rounded border border-gray-700 bg-gray-800 text-sm text-gray-200 px-3 py-2 h-16 resize-none focus:outline-none focus:border-blue-500"
            />
          </div>

          {/* Actions */}
          <div className="flex gap-2 justify-end border-t border-gray-800 pt-4 mt-2">
            <button
              type="button"
              onClick={onClose}
              disabled={busy}
              className="px-4 py-2 rounded bg-gray-800 text-sm font-medium text-gray-300 hover:text-white hover:bg-gray-700 transition-colors"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy}
              className="px-4 py-2 rounded bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-sm font-medium text-white transition-colors"
            >
              {busy ? 'Logging...' : 'Log Position'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}