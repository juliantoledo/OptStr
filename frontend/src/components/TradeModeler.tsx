import { pct, usd } from '../lib/fmt'
import type { TradeModel } from '../lib/types'

interface Props {
  model: TradeModel
  contracts: number
  onContractsChange: (n: number) => void
  onLogPosition?: () => void
}

function Row({ label, value, highlight }: { label: string; value: string; highlight?: boolean }) {
  return (
    <div className="flex justify-between items-baseline py-1.5 border-b border-gray-800 last:border-0">
      <span className="text-xs text-gray-500">{label}</span>
      <span className={`text-sm font-medium tabular-nums ${highlight ? 'text-green-400' : 'text-gray-200'}`}>
        {value}
      </span>
    </div>
  )
}

export default function TradeModeler({ model, contracts, onContractsChange, onLogPosition }: Props) {
  const yld = parseFloat(model.annualized_yield) * 100

  return (
    <div className="rounded-lg bg-gray-900 border border-blue-800/60 px-4 py-4 space-y-3">
      <div className="flex items-center justify-between">
        <p className="text-xs font-medium text-blue-400 uppercase tracking-wide">
          Trade Model — {model.symbol}{' '}
          {model.strategy === 'COVERED_CALL' ? 'CC' : 'CSP'}{' '}
          ${model.strike} exp {model.expiration}
        </p>
        <div className="flex items-center gap-2">
          <label className="text-xs text-gray-500">Contracts</label>
          <input
            type="number"
            min={1}
            max={100}
            value={contracts}
            onChange={(e) => onContractsChange(Math.max(1, parseInt(e.target.value) || 1))}
            className="w-14 text-center text-sm bg-gray-800 border border-gray-700 rounded px-2 py-0.5 text-white"
          />
        </div>
      </div>

      <div>
        <Row label="DTE" value={`${model.dte} days`} />
        <Row label="Mark price" value={`${usd(model.mark_price, 2)} / share`} />
        <Row
          label={`Est. premium (${contracts} contract${contracts !== 1 ? 's' : ''})`}
          value={usd(parseFloat(model.total_premium))}
          highlight
        />
        <Row label="Capital at risk" value={usd(model.capital_at_risk, 0)} />
        <Row label="Return on capital" value={pct(parseFloat(model.return_on_capital) * 100, 2)} />
        <Row label="Annualized yield" value={pct(yld, 1)} highlight={yld > 0} />
        <Row
          label={
            model.strategy === 'COVERED_CALL'
              ? 'Stock floor (premium protection)'
              : 'Breakeven if assigned'
          }
          value={usd(model.breakeven)}
        />
      </div>

      {onLogPosition && (
        <div className="pt-2 border-t border-gray-800 flex justify-end">
          <button
            type="button"
            onClick={onLogPosition}
            className="px-4 py-1.5 rounded bg-blue-600 hover:bg-blue-500 text-xs font-semibold text-white transition-colors"
          >
            Log this position
          </button>
        </div>
      )}
    </div>
  )
}
