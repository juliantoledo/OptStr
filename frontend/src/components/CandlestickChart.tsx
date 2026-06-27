import { useEffect, useRef } from 'react'
import {
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  IPriceLine,
  LineStyle,
  createChart,
  type IChartApi,
  type ISeriesApi,
} from 'lightweight-charts'
import type { Candle } from '../lib/types'

export interface StrikeLine {
  price: number
  label: string
  color: string
}

interface Props {
  candles: Candle[]
  strikeLines?: StrikeLine[]
  height?: number
}

export default function CandlestickChart({ candles, strikeLines = [], height = 320 }: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<IChartApi | null>(null)
  const seriesRef = useRef<ISeriesApi<'Candlestick'> | null>(null)
  const priceLinesRef = useRef<IPriceLine[]>([])

  // Create chart on mount
  useEffect(() => {
    if (!containerRef.current) return

    const chart = createChart(containerRef.current, {
      width: containerRef.current.clientWidth,
      height,
      layout: {
        background: { type: ColorType.Solid, color: '#111827' },
        textColor: '#9ca3af',
      },
      grid: {
        vertLines: { color: '#1f2937' },
        horzLines: { color: '#1f2937' },
      },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: '#374151' },
      timeScale: { borderColor: '#374151', timeVisible: false },
    })

    const series = chart.addSeries(CandlestickSeries, {
      upColor: '#10b981',
      downColor: '#ef4444',
      borderVisible: false,
      wickUpColor: '#10b981',
      wickDownColor: '#ef4444',
    })

    chartRef.current = chart
    seriesRef.current = series

    // Fit content whenever the chart loads
    chart.timeScale().fitContent()

    // Resize observer
    const observer = new ResizeObserver((entries) => {
      const w = entries[0]?.contentRect.width
      if (w) chart.applyOptions({ width: w })
    })
    observer.observe(containerRef.current)

    return () => {
      observer.disconnect()
      chart.remove()
      chartRef.current = null
      seriesRef.current = null
    }
  }, [height]) // chart is recreated only when height changes; data/lines managed in own effects

  // Update candle data
  useEffect(() => {
    if (!seriesRef.current || candles.length === 0) return
    seriesRef.current.setData(
      candles.map((c) => ({
        time: c.date,
        open: Number(c.open),
        high: Number(c.high),
        low: Number(c.low),
        close: Number(c.close),
      })),
    )
    chartRef.current?.timeScale().fitContent()
  }, [candles])

  // Update strike lines
  useEffect(() => {
    if (!seriesRef.current) return

    // Remove old lines
    priceLinesRef.current.forEach((pl) => seriesRef.current?.removePriceLine(pl))
    priceLinesRef.current = []

    // Add new lines
    strikeLines.forEach(({ price, label, color }) => {
      const pl = seriesRef.current!.createPriceLine({
        price,
        color,
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: label,
      })
      priceLinesRef.current.push(pl)
    })
  }, [strikeLines])

  return <div ref={containerRef} className="rounded-lg overflow-hidden" />
}
