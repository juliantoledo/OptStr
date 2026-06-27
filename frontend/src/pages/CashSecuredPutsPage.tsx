import { useQuery } from '@tanstack/react-query'
import AppShell from '../components/AppShell'
import KPICard from '../components/KPICard'
import PositionsTable from '../components/PositionsTable'
import { api } from '../lib/api'
import { usd } from '../lib/fmt'

export default function CashSecuredPutsPage() {
  const { data = [], isError } = useQuery({
    queryKey: ['positions'],
    queryFn: api.positions,
  })

  const open = data.filter((p) => p.status === 'OPEN' && p.strategy === 'CASH_SECURED_PUT')
  const totalPremium = open.reduce((sum, p) => sum + parseFloat(p.premium_received), 0)
  const cashSecured = open.reduce(
    (sum, p) => sum + parseFloat(p.strike) * 100 * p.contracts,
    0,
  )

  return (
    <AppShell>
      <div className="space-y-5 max-w-6xl">
        <div>
          <h1 className="text-xl font-semibold">Cash-Secured Puts</h1>
          <p className="text-sm text-gray-500 mt-0.5">
            Open CSP positions — shares assigned if stock closes below strike at expiration
          </p>
        </div>

        <div className="grid grid-cols-3 gap-3">
          <KPICard label="Open CSPs" value={String(open.length)} />
          <KPICard
            label="Cash Secured"
            value={usd(cashSecured, 0)}
            sub="Total capital at risk"
          />
          <KPICard
            label="Premium Collected"
            value={usd(totalPremium)}
            positive={totalPremium > 0}
          />
        </div>

        {isError ? (
          <div className="rounded-md bg-red-950/40 border border-red-800 px-4 py-3 text-sm text-red-300">
            Could not load positions.
          </div>
        ) : (
          <PositionsTable positions={open} filterStrategy="CASH_SECURED_PUT" />
        )}
      </div>
    </AppShell>
  )
}
