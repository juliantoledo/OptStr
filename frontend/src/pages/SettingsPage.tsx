import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import AppShell from '../components/AppShell'
import { api } from '../lib/api'

export default function SettingsPage() {
  const qc = useQueryClient()
  const { data, isLoading } = useQuery({ queryKey: ['settings'], queryFn: api.settings })

  const [fee, setFee] = useState<string | null>(null)
  const [currency, setCurrency] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)

  const mutation = useMutation({
    mutationFn: () =>
      api.updateSettings({
        ...(fee !== null ? { default_fee_per_contract: fee } : {}),
        ...(currency !== null ? { display_currency: currency } : {}),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['settings'] })
      setSaved(true)
      setTimeout(() => setSaved(false), 3000)
    },
  })

  const currentFee = fee ?? data?.default_fee_per_contract ?? ''
  const currentCurrency = currency ?? data?.display_currency ?? ''

  if (isLoading) {
    return (
      <AppShell>
        <div className="text-sm text-gray-500 animate-pulse">Loading settings…</div>
      </AppShell>
    )
  }

  return (
    <AppShell>
      <div className="max-w-lg space-y-6">
        <div>
          <h1 className="text-xl font-semibold">Settings</h1>
          <p className="text-sm text-gray-500 mt-0.5">Preferences saved per user account</p>
        </div>

        <div className="rounded-lg bg-gray-900 border border-gray-800 p-5 space-y-5">
          <div className="space-y-1.5">
            <label className="text-sm font-medium text-gray-300" htmlFor="fee">
              Default fee per contract ($)
            </label>
            <p className="text-xs text-gray-500">
              Pre-filled when opening a new position. Applies per contract (not per share).
            </p>
            <input
              id="fee"
              type="number"
              step="0.01"
              min="0"
              value={currentFee}
              onChange={(e) => setFee(e.target.value)}
              className="w-40 rounded-md bg-gray-800 border border-gray-700 px-3 py-1.5
                         text-sm text-gray-100 focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>

          <div className="space-y-1.5">
            <label className="text-sm font-medium text-gray-300" htmlFor="currency">
              Display currency
            </label>
            <p className="text-xs text-gray-500">
              ISO 4217 code shown next to monetary values (cosmetic only; data is stored in USD).
            </p>
            <input
              id="currency"
              type="text"
              maxLength={10}
              value={currentCurrency}
              onChange={(e) => setCurrency(e.target.value.toUpperCase())}
              className="w-28 rounded-md bg-gray-800 border border-gray-700 px-3 py-1.5
                         text-sm text-gray-100 font-mono uppercase focus:outline-none focus:ring-1 focus:ring-blue-500"
            />
          </div>

          <div className="flex items-center gap-3 pt-1">
            <button
              onClick={() => mutation.mutate()}
              disabled={mutation.isPending}
              className="px-4 py-1.5 rounded-md bg-blue-600 hover:bg-blue-500 text-sm text-white
                         font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {mutation.isPending ? 'Saving…' : 'Save'}
            </button>
            {saved && (
              <span className="text-sm text-green-400">Saved!</span>
            )}
            {mutation.isError && (
              <span className="text-sm text-red-400">Failed to save.</span>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  )
}
