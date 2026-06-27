import { useQuery } from '@tanstack/react-query'
import AppShell from '../components/AppShell'
import IncomeChart from '../components/IncomeChart'
import KPICard from '../components/KPICard'
import PnlChart from '../components/PnlChart'
import PositionsTable from '../components/PositionsTable'
import UpcomingExpirationsCard from '../components/UpcomingExpirationsCard'
import { api } from '../lib/api'
import { pct, usd } from '../lib/fmt'

function ErrorBanner({ message }: { message: string }) {
  return (
    <div className="rounded-md bg-red-950/40 border border-red-800 px-4 py-3 text-sm text-red-300">
      {message}
    </div>
  )
}

export default function DashboardPage() {
  const kpis = useQuery({ queryKey: ['kpis'], queryFn: api.kpis })
  const income = useQuery({ queryKey: ['monthly-income'], queryFn: api.monthlyIncome })
  const pnlCurve = useQuery({ queryKey: ['pnl-curve'], queryFn: api.pnlCurve })
  const positions = useQuery({ queryKey: ['positions'], queryFn: api.positions })

  const openPositions = positions.data?.filter((p) => p.status === 'OPEN' || p.status === 'NEEDS_REVIEW') ?? []

  const pnl = parseFloat(kpis.data?.realized_pnl ?? '0')
  const upnl = parseFloat(kpis.data?.unrealized_pnl ?? '0')

  return (
    <AppShell>
      <div className="space-y-6 max-w-6xl">
        <div>
          <h1 className="text-xl font-semibold">Dashboard</h1>
          <p className="text-sm text-gray-500 mt-0.5">Portfolio overview</p>
        </div>

        {kpis.isError && <ErrorBanner message="Could not load KPIs." />}

        {/* KPI cards */}
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
          <KPICard
            label="Premium MTD"
            value={kpis.data ? usd(kpis.data.total_premium_mtd) : '—'}
            positive={parseFloat(kpis.data?.total_premium_mtd ?? '0') > 0}
          />
          <KPICard
            label="Premium YTD"
            value={kpis.data ? usd(kpis.data.total_premium_ytd) : '—'}
            positive={parseFloat(kpis.data?.total_premium_ytd ?? '0') > 0}
          />
          <KPICard
            label="All-time Premium"
            value={kpis.data ? usd(kpis.data.total_premium_all_time) : '—'}
          />
          <KPICard
            label="Realized P&L"
            value={kpis.data ? usd(kpis.data.realized_pnl) : '—'}
            positive={pnl > 0}
            negative={pnl < 0}
          />
          <KPICard
            label="Unrealized P&L"
            value={kpis.data ? usd(kpis.data.unrealized_pnl) : '—'}
            positive={upnl > 0}
            negative={upnl < 0}
            sub="Based on current marks"
          />
          <KPICard
            label="Open Positions"
            value={kpis.data ? String(kpis.data.open_positions_count) : '—'}
          />
          <KPICard
            label="Win Rate"
            value={kpis.data ? pct(kpis.data.win_rate) : '—'}
            positive={parseFloat(kpis.data?.win_rate ?? '0') >= 50}
          />
        </div>

        {/* Charts */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {income.data && income.data.length > 0 && (
            <IncomeChart data={income.data} />
          )}
          {pnlCurve.data && pnlCurve.data.length > 0 && (
            <PnlChart data={pnlCurve.data} />
          )}
          {income.data?.length === 0 && pnlCurve.data?.length === 0 && (
            <div className="col-span-2 rounded-lg bg-gray-900 border border-gray-800 px-4 py-10 text-center">
              <p className="text-sm text-gray-500">No activity yet — open a position to see charts.</p>
            </div>
          )}
        </div>

        {/* Upcoming expirations */}
        <UpcomingExpirationsCard />

        {/* Open positions */}
        <div>
          <h2 className="text-sm font-medium text-gray-400 uppercase tracking-wide mb-3">
            Open Positions
          </h2>
          {positions.isError ? (
            <ErrorBanner message="Could not load positions." />
          ) : (
            <PositionsTable positions={openPositions} />
          )}
        </div>
      </div>
    </AppShell>
  )
}
