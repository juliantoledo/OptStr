import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { usd } from '../lib/fmt'
import type { PnlPoint } from '../lib/types'

interface Props {
  data: PnlPoint[]
}

export default function PnlChart({ data }: Props) {
  const chartData = data.map((d) => ({
    date: d.date.slice(0, 7),   // YYYY-MM for X-axis labels
    pnl: parseFloat(d.cumulative_pnl),
    fullDate: d.date,
  }))

  return (
    <div className="rounded-lg bg-gray-900 border border-gray-800 px-4 py-4">
      <p className="text-xs font-medium text-gray-500 uppercase tracking-wide mb-4">
        Cumulative Realized P&amp;L
      </p>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={chartData} margin={{ top: 4, right: 8, left: 8, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
          <XAxis
            dataKey="date"
            tick={{ fill: '#6b7280', fontSize: 11 }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            tick={{ fill: '#6b7280', fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            tickFormatter={(v) => `$${v}`}
            width={60}
          />
          <ReferenceLine y={0} stroke="#4b5563" strokeDasharray="4 2" />
          <Tooltip
            contentStyle={{ backgroundColor: '#111827', border: '1px solid #374151' }}
            labelStyle={{ color: '#d1d5db' }}
            formatter={(v) => [usd(Number(v)), 'Cumulative P&L']}
          />
          <Line
            type="monotone"
            dataKey="pnl"
            stroke="#10b981"
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 4, fill: '#10b981' }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}
