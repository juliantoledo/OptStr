interface Props {
  label: string
  value: string
  sub?: string
  positive?: boolean   // green tint
  negative?: boolean   // red tint
}

export default function KPICard({ label, value, sub, positive, negative }: Props) {
  const valueClass = positive
    ? 'text-green-400'
    : negative
      ? 'text-red-400'
      : 'text-white'

  return (
    <div className="rounded-lg bg-gray-900 border border-gray-800 px-4 py-4 space-y-1">
      <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">{label}</p>
      <p className={`text-2xl font-semibold tabular-nums ${valueClass}`}>{value}</p>
      {sub && <p className="text-xs text-gray-500">{sub}</p>}
    </div>
  )
}
