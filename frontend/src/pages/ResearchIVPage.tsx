import { useEffect, useState } from 'react';
import { formatPrice, toJalaliDate, toPersianDigits } from '../lib/format';
import {
  getIVSmile,
  getIVvsRV,
  IVSmileResponse,
  IVvsRVResponse,
} from '../lib/research';
import { getUnderlyings, UnderlyingItem } from '../lib/underlyings';
import './ResearchIVPage.css';

const EXPIRY_COLORS = ['#FF5A1F', '#3D52B0', '#16A34A', '#9333EA', '#0891B2'];

function pct(v: number): string {
  return `${toPersianDigits((v * 100).toFixed(1))}٪`;
}

export function ResearchIVPage() {
  const [underlyings, setUnderlyings] = useState<UnderlyingItem[]>([]);
  const [selectedId, setSelectedId] = useState<number>(11); // خودرو default
  const [smile, setSmile] = useState<IVSmileResponse | null>(null);
  const [ivRv, setIvRv] = useState<IVvsRVResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  useEffect(() => {
    getUnderlyings(1, 50)
      .then((res) => {
        const resolved = res.items.filter((u) => u.ins_code && u.active_options_count > 0);
        setUnderlyings(resolved);
        if (resolved.length > 0 && !resolved.some((u) => u.id === 11)) {
          setSelectedId(resolved[0].id);
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    setLoading(true);
    Promise.all([getIVSmile(selectedId), getIVvsRV(selectedId)])
      .then(([s, r]) => {
        setSmile(s);
        setIvRv(r);
        setLoading(false);
      })
      .catch(() => setLoading(false));
  }, [selectedId]);

  // --- Smile Chart Geometry ---
  const renderSmileChart = () => {
    if (!smile || smile.points.length === 0) {
      return <div className="empty-state">داده‌ای برای نمودار سمایل این نماد یافت نشد.</div>;
    }

    const W = 920;
    const H = 300;
    const padL = 56;
    const padR = 24;
    const padT = 20;
    const padB = 36;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const topExpiries = smile.expiries.slice(0, 4);
    const pts = smile.points.filter((p) => topExpiries.includes(p.expiry_date));
    const minK = Math.min(...pts.map((p) => p.strike_price));
    const maxK = Math.max(...pts.map((p) => p.strike_price));
    const spanK = Math.max(1, maxK - minK);

    const minIV = Math.max(0, Math.min(...pts.map((p) => p.iv_annual)) - 0.05);
    const maxIV = Math.max(...pts.map((p) => p.iv_annual)) + 0.05;
    const spanIV = Math.max(0.05, maxIV - minIV);

    const xOf = (k: number) => padL + ((k - minK) / spanK) * plotW;
    const yOf = (iv: number) => padT + ((maxIV - iv) / spanIV) * plotH;

    return (
      <>
        <div className="legend-row">
          {topExpiries.map((exp, idx) => (
            <span key={exp} className="legend-item">
              <span
                className="legend-dot"
                style={{ backgroundColor: EXPIRY_COLORS[idx % EXPIRY_COLORS.length] }}
              />
              سررسید {toJalaliDate(exp)}
            </span>
          ))}
          {smile.spot_price > 0 && (
            <span className="legend-item">
              | قیمت سهم پایه: <strong>{formatPrice(smile.spot_price)} ریال</strong>
            </span>
          )}
        </div>

        <svg viewBox={`0 0 ${W} ${H}`} className="svg-plot">
          {[0, 0.25, 0.5, 0.75, 1].map((r, i) => {
            const val = minIV + spanIV * r;
            const y = yOf(val);
            return (
              <g key={i}>
                <line x1={padL} y1={y} x2={W - padR} y2={y} stroke="#E2E5EA" strokeDasharray="3 3" />
                <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="11" fill="#6B7280">
                  {pct(val)}
                </text>
              </g>
            );
          })}

          {smile.spot_price >= minK && smile.spot_price <= maxK && (
            <line
              x1={xOf(smile.spot_price)}
              y1={padT}
              x2={xOf(smile.spot_price)}
              y2={H - padB}
              stroke="#1C1C1E"
              strokeDasharray="5 4"
              strokeWidth="1.5"
            />
          )}

          {topExpiries.map((exp, idx) => {
            const color = EXPIRY_COLORS[idx % EXPIRY_COLORS.length];
            const expPts = pts
              .filter((p) => p.expiry_date === exp)
              .sort((a, b) => a.strike_price - b.strike_price);
            const pathD = expPts
              .map((p, i) => `${i === 0 ? 'M' : 'L'} ${xOf(p.strike_price).toFixed(1)} ${yOf(p.iv_annual).toFixed(1)}`)
              .join(' ');
            return (
              <g key={exp}>
                <path d={pathD} fill="none" stroke={color} strokeWidth="2.2" />
                {expPts.map((p) => (
                  <circle
                    key={p.option_ins_code}
                    cx={xOf(p.strike_price)}
                    cy={yOf(p.iv_annual)}
                    r="4"
                    fill={color}
                  >
                    <title>
                      {p.option_symbol} | اعمال: {formatPrice(p.strike_price)} | IV: {(p.iv_annual * 100).toFixed(1)}%
                    </title>
                  </circle>
                ))}
              </g>
            );
          })}

          {[0, 0.25, 0.5, 0.75, 1].map((r, i) => {
            const k = minK + spanK * r;
            return (
              <text key={i} x={xOf(k)} y={H - 10} textAnchor="middle" fontSize="11" fill="#6B7280">
                {formatPrice(Math.round(k))}
              </text>
            );
          })}
        </svg>
      </>
    );
  };

  // --- IV vs RV Time Series Chart ---
  const renderIVvsRVChart = () => {
    if (!ivRv || ivRv.series.length === 0) {
      return <div className="empty-state">داده کافی برای مقایسه IV و RV این نماد وجود ندارد.</div>;
    }

    const W = 920;
    const H = 280;
    const padL = 56;
    const padR = 24;
    const padT = 20;
    const padB = 34;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const series = ivRv.series;
    const allVals = series.flatMap((s) => [s.mean_iv, s.mean_rv]);
    const minV = Math.max(0, Math.min(...allVals) - 0.05);
    const maxV = Math.max(...allVals) + 0.05;
    const spanV = Math.max(0.05, maxV - minV);

    const xOf = (i: number) =>
      padL + (series.length > 1 ? (i / (series.length - 1)) * plotW : plotW / 2);
    const yOf = (v: number) => padT + ((maxV - v) / spanV) * plotH;

    const ivPath = series
      .map((s, i) => `${i === 0 ? 'M' : 'L'} ${xOf(i).toFixed(1)} ${yOf(s.mean_iv).toFixed(1)}`)
      .join(' ');
    const rvPath = series
      .map((s, i) => `${i === 0 ? 'M' : 'L'} ${xOf(i).toFixed(1)} ${yOf(s.mean_rv).toFixed(1)}`)
      .join(' ');

    return (
      <>
        <div className="legend-row">
          <span className="legend-item">
            <span className="legend-dot" style={{ backgroundColor: '#FF5A1F' }} />
            نوسان ضمنی بازار (IV)
          </span>
          <span className="legend-item">
            <span className="legend-dot" style={{ backgroundColor: '#3D52B0' }} />
            نوسان واقعی رخ‌داده در دوره بعد (Realized Volatility)
          </span>
        </div>

        <svg viewBox={`0 0 ${W} ${H}`} className="svg-plot">
          {[0, 0.25, 0.5, 0.75, 1].map((r, i) => {
            const val = minV + spanV * r;
            const y = yOf(val);
            return (
              <g key={i}>
                <line x1={padL} y1={y} x2={W - padR} y2={y} stroke="#E2E5EA" strokeDasharray="3 3" />
                <text x={padL - 8} y={y + 4} textAnchor="end" fontSize="11" fill="#6B7280">
                  {pct(val)}
                </text>
              </g>
            );
          })}

          <path d={ivPath} fill="none" stroke="#FF5A1F" strokeWidth="2.2" />
          <path d={rvPath} fill="none" stroke="#3D52B0" strokeWidth="2.2" />

          {[0, Math.floor(series.length / 2), series.length - 1]
            .filter((v, idx, arr) => v >= 0 && arr.indexOf(v) === idx)
            .map((i) => (
              <text key={i} x={xOf(i)} y={H - 10} textAnchor="middle" fontSize="11" fill="#6B7280">
                {toJalaliDate(series[i].trade_date)}
              </text>
            ))}
        </svg>
      </>
    );
  };

  return (
    <div className="research-page">
      <div className="research-hero">
        <div>
          <h1>پژوهش فاز ۲ — نوسان ضمنی (IV) در برابر نوسان واقعی (RV)</h1>
          <p>
            مدل Black-Scholes (نرخ بدون ریسک ۳۰٪ سالانه) روی قراردادهای اختیار معامله تهران
          </p>
        </div>

        <select
          className="ua-select"
          value={selectedId}
          onChange={(e) => setSelectedId(Number(e.target.value))}
        >
          {underlyings.map((u) => (
            <option key={u.id} value={u.id}>
              {u.symbol}
            </option>
          ))}
        </select>
      </div>

      {!loading && ivRv && ivRv.summary.sample_days > 0 && (
        <div className="research-kpi-grid">
          <div className="r-kpi">
            <span className="r-kpi-label">میانگین نوسان ضمنی (IV)</span>
            <span className="r-kpi-val orange">{pct(ivRv.summary.mean_iv)}</span>
          </div>
          <div className="r-kpi">
            <span className="r-kpi-label">میانگین نوسان واقعی (RV)</span>
            <span className="r-kpi-val blue">{pct(ivRv.summary.mean_rv)}</span>
          </div>
          <div className="r-kpi">
            <span className="r-kpi-label">بایاس (IV − RV)</span>
            <span className="r-kpi-val">{pct(ivRv.summary.bias)}</span>
          </div>
          <div className="r-kpi">
            <span className="r-kpi-label">خطای میانگین (MAE)</span>
            <span className="r-kpi-val">{pct(ivRv.summary.mae)}</span>
          </div>
          <div className="r-kpi">
            <span className="r-kpi-label">ریشه میانگین مربعات (RMSE)</span>
            <span className="r-kpi-val">{pct(ivRv.summary.rmse)}</span>
          </div>
          <div className="r-kpi">
            <span className="r-kpi-label">همبستگی (Correlation)</span>
            <span className="r-kpi-val">{toPersianDigits(ivRv.summary.correlation.toFixed(2))}</span>
          </div>
        </div>
      )}

      <div className="chart-section">
        <div className="chart-section-header">
          <h2>
            سمایل نوسان ضمنی (IV Smile) — {smile?.symbol || ''}
            {smile?.trade_date ? ` (${toJalaliDate(smile.trade_date)})` : ''}
          </h2>
        </div>
        {loading ? <div className="empty-state">در حال بارگذاری...</div> : renderSmileChart()}
      </div>

      <div className="chart-section">
        <div className="chart-section-header">
          <h2>
            مقایسه انتظار بازار (IV) با نوسان واقعی دوره بعد (RV) — {ivRv?.symbol || ''}
          </h2>
        </div>
        {loading ? <div className="empty-state">در حال بارگذاری...</div> : renderIVvsRVChart()}
      </div>
    </div>
  );
}

export default ResearchIVPage;
