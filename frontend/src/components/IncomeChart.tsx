import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { monthLabel, usd } from '../lib/fmt'
import type { MonthlyIncome } from '../lib/types'

interface Props {
  data: MonthlyIncome[]
}

export default function IncomeChart({ data }: Props) {
  const chartData = data.map((d) => ({
    month: monthLabel(d.year, d.month),
    premium: parseFloat(d.total_premium),
  }))

  return (
    <div className="rounded-lg bg-gray-900 border border-gray-800 px-4 py-4">
      <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-4">
        Monthly Premium Income
      </p>
      <ResponsiveContainer width="100%" height={200}>
        <BarChart data={chartData} margin={{ top: 0, right: 8, left: 8, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#374151" vertical={false} />
          <XAxis
            dataKey="month"
            tick={{ fill: '#6b7280', fontSize: 11 }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            tick={{ fill: '#6b7280', fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            tickFormatter={(v) => `$${v}`}
            width={52}
          />
          <Tooltip
            contentStyle={{ backgroundColor: '#111827', border: '1px solid #374151' }}
            labelStyle={{ color: '#d1d5db' }}
            formatter={(v) => [usd(Number(v)), 'Premium']}
          />
          <Bar dataKey="premium" fill="#3b82f6" radius={[3, 3, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
