import { useState } from 'react';
import { formatPrice, toPersianDigits } from '../lib/format';
import { CandleItem } from '../lib/market';

interface CandlestickChartProps {
  candles: CandleItem[];
}

export function CandlestickChart({ candles }: CandlestickChartProps) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  if (!candles || candles.length === 0) {
    return (
      <div className="empty-state">
        <p>کندلی برای این تایم‌فریم ثبت نشده است.</p>
      </div>
    );
  }

  const width = 960;
  const priceHeight = 260;
  const volHeight = 64;
  const padTop = 16;
  const padBottom = 16;
  const padLeft = 16;
  const padRight = 68;
  const totalHeight = priceHeight + volHeight + padTop + padBottom + 16;

  const minPrice = Math.min(...candles.map((c) => c.low));
  const maxPrice = Math.max(...candles.map((c) => c.high));
  const priceSpan = Math.max(1, maxPrice - minPrice);
  const maxVol = Math.max(1, ...candles.map((c) => c.volume));

  const plotW = width - padLeft - padRight;
  const stepX = plotW / candles.length;
  const barW = Math.max(2, Math.min(12, stepX * 0.65));

  const yPrice = (p: number) =>
    padTop + ((maxPrice - p) / priceSpan) * priceHeight;

  const volTop = padTop + priceHeight + 16;
  const yVol = (v: number) => volTop + volHeight - (v / maxVol) * volHeight;

  const hovered = hoveredIdx !== null ? candles[hoveredIdx] : candles[candles.length - 1];

  const formatBucketTime = (iso: string) =>
    new Intl.DateTimeFormat('fa-IR-u-ca-persian', {
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    }).format(new Date(iso));

  const gridLevels = [0, 0.25, 0.5, 0.75, 1].map((r) => minPrice + priceSpan * r);

  return (
    <div className="chart-container">
      {hovered && (
        <div className="chart-hud">
          <span>زمان: <strong>{formatBucketTime(hovered.bucket_start_utc)}</strong></span>
          <span>باز: <strong>{formatPrice(hovered.open)}</strong></span>
          <span>بیشترین: <strong>{formatPrice(hovered.high)}</strong></span>
          <span>کمترین: <strong>{formatPrice(hovered.low)}</strong></span>
          <span>بسته: <strong>{formatPrice(hovered.close)}</strong></span>
          <span>حجم: <strong>{toPersianDigits(hovered.volume)}</strong></span>
        </div>
      )}

      <svg
        viewBox={`0 0 ${width} ${totalHeight}`}
        className="candle-svg"
        onMouseLeave={() => setHoveredIdx(null)}
      >
        {/* Horizontal price grid */}
        {gridLevels.map((lvl, idx) => {
          const y = yPrice(lvl);
          return (
            <g key={idx}>
              <line
                x1={padLeft}
                y1={y}
                x2={width - padRight}
                y2={y}
                stroke="#E2E5EA"
                strokeDasharray="3 3"
              />
              <text
                x={width - padRight + 8}
                y={y + 4}
                fill="#6B7280"
                fontSize="11"
                fontFamily="Vazirmatn, sans-serif"
              >
                {formatPrice(Math.round(lvl))}
              </text>
            </g>
          );
        })}

        {/* Candles + Volume bars */}
        {candles.map((c, idx) => {
          const cx = padLeft + idx * stepX + stepX / 2;
          const isUp = c.close >= c.open;
          const color = isUp ? '#16A34A' : '#DC2626';
          const yOpen = yPrice(c.open);
          const yClose = yPrice(c.close);
          const bodyTop = Math.min(yOpen, yClose);
          const bodyH = Math.max(2, Math.abs(yClose - yOpen));
          const vY = yVol(c.volume);
          const vH = Math.max(1, volTop + volHeight - vY);
          const isHovered = hoveredIdx === idx;

          return (
            <g
              key={c.bucket_start_utc}
              onMouseEnter={() => setHoveredIdx(idx)}
              style={{ cursor: 'crosshair' }}
            >
              {isHovered && (
                <rect
                  x={padLeft + idx * stepX}
                  y={padTop}
                  width={stepX}
                  height={priceHeight + volHeight + 16}
                  fill="rgba(255, 90, 31, 0.08)"
                />
              )}
              {/* Wick */}
              <line
                x1={cx}
                y1={yPrice(c.high)}
                x2={cx}
                y2={yPrice(c.low)}
                stroke={color}
                strokeWidth="1.5"
              />
              {/* Body */}
              <rect
                x={cx - barW / 2}
                y={bodyTop}
                width={barW}
                height={bodyH}
                fill={color}
                rx="1"
              />
              {/* Volume bar */}
              <rect
                x={cx - barW / 2}
                y={vY}
                width={barW}
                height={vH}
                fill={isUp ? 'rgba(22, 163, 74, 0.35)' : 'rgba(220, 38, 38, 0.35)'}
                rx="1"
              />
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export default CandlestickChart;
