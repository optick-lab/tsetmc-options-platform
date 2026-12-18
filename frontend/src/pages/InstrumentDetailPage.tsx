import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { CandlestickChart } from '../components/CandlestickChart';
import { formatPrice, toJalaliDate, toPersianDigits } from '../lib/format';
import {
  CandleItem,
  DailyPriceItem,
  getInstrumentCandles,
  getInstrumentDaily,
  getInstrumentTicks,
  TickItem,
} from '../lib/market';
import './InstrumentDetailPage.css';

const TIMEFRAMES: Array<'1m' | '5m' | '15m' | '1h'> = ['1m', '5m', '15m', '1h'];

function formatHeven(hEven: number): string {
  const s = String(hEven).padStart(6, '0');
  return `${s.slice(0, 2)}:${s.slice(2, 4)}:${s.slice(4, 6)}`;
}

export function InstrumentDetailPage() {
  const { insCode } = useParams<{ insCode: string }>();
  const navigate = useNavigate();

  const [timeframe, setTimeframe] = useState<'1m' | '5m' | '15m' | '1h'>('5m');
  const [candles, setCandles] = useState<CandleItem[]>([]);
  const [daily, setDaily] = useState<DailyPriceItem[]>([]);
  const [ticks, setTicks] = useState<TickItem[]>([]);
  const [selectedDate, setSelectedDate] = useState<string>('');
  const [activeTab, setActiveTab] = useState<'daily' | 'ticks'>('daily');
  const [loadingChart, setLoadingChart] = useState(true);

  useEffect(() => {
    if (!insCode) return;
    setLoadingChart(true);
    getInstrumentCandles(insCode, timeframe, 120)
      .then((res) => {
        setCandles(res || []);
        setLoadingChart(false);
      })
      .catch(() => {
        setCandles([]);
        setLoadingChart(false);
      });
  }, [insCode, timeframe]);

  useEffect(() => {
    if (!insCode) return;
    getInstrumentDaily(insCode, 100)
      .then((res) => setDaily(res || []))
      .catch(() => setDaily([]));
  }, [insCode]);

  useEffect(() => {
    if (!insCode) return;
    getInstrumentTicks(insCode, selectedDate || undefined, 200)
      .then((res) => setTicks(res || []))
      .catch(() => setTicks([]));
  }, [insCode, selectedDate]);

  return (
    <div className="instrument-detail-page">
      <div className="instrument-header-card">
        <button
          type="button"
          className="back-link"
          style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 0 }}
          onClick={() => navigate(-1)}
        >
          <span>→</span>
          <span>بازگشت</span>
        </button>

        <div className="instrument-header-row">
          <div>
            <h1>جزئیات و نمودار ابزار</h1>
            <span className="meta-chip code" dir="ltr" style={{ marginTop: 8 }}>
              insCode: {insCode}
            </span>
          </div>

          <div className="tf-bar">
            {TIMEFRAMES.map((tf) => (
              <button
                key={tf}
                type="button"
                className={`tf-btn ${timeframe === tf ? 'active' : ''}`}
                onClick={() => setTimeframe(tf)}
              >
                {tf}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="chart-card">
        {loadingChart ? (
          <div className="empty-state">
            <p>در حال بارگذاری نمودار کندلی...</p>
          </div>
        ) : (
          <CandlestickChart candles={candles} />
        )}
      </div>

      <div className="table-card">
        <div className="detail-tabs">
          <button
            type="button"
            className={`filter-btn ${activeTab === 'daily' ? 'active' : ''}`}
            onClick={() => setActiveTab('daily')}
          >
            تاریخچه روزانه ({toPersianDigits(daily.length)})
          </button>
          <button
            type="button"
            className={`filter-btn ${activeTab === 'ticks' ? 'active' : ''}`}
            onClick={() => setActiveTab('ticks')}
          >
            ریزمعاملات / تیک ({toPersianDigits(ticks.length)})
            {selectedDate ? ` — ${toJalaliDate(selectedDate)}` : ''}
          </button>
          {selectedDate && (
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setSelectedDate('')}
            >
              حذف فیلتر تاریخ
            </button>
          )}
        </div>

        {activeTab === 'daily' ? (
          <div className="table-wrapper" style={{ marginTop: 12 }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>تاریخ (شمسی)</th>
                  <th>اولین</th>
                  <th>بیشترین</th>
                  <th>کمترین</th>
                  <th>آخرین</th>
                  <th>پایانی</th>
                  <th>تعداد معامله</th>
                  <th>حجم</th>
                </tr>
              </thead>
              <tbody>
                {daily.map((d) => (
                  <tr
                    key={d.trade_date}
                    className="clickable-row"
                    title="کلیک برای مشاهده ریزمعاملات این روز"
                    onClick={() => {
                      setSelectedDate(d.trade_date);
                      setActiveTab('ticks');
                    }}
                  >
                    <td className="date-cell">{toJalaliDate(d.trade_date)}</td>
                    <td>{d.price_first !== null ? formatPrice(d.price_first) : '—'}</td>
                    <td>{d.price_max !== null ? formatPrice(d.price_max) : '—'}</td>
                    <td>{d.price_min !== null ? formatPrice(d.price_min) : '—'}</td>
                    <td>{d.p_dr_cot_val !== null ? formatPrice(d.p_dr_cot_val) : '—'}</td>
                    <td className="strike-cell">
                      {d.p_closing !== null ? formatPrice(d.p_closing) : '—'}
                    </td>
                    <td>{toPersianDigits(d.z_tot_tran)}</td>
                    <td>{toPersianDigits(d.q_tot_tran_5j)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="table-wrapper" style={{ marginTop: 12 }}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>شماره (nTran)</th>
                  <th>تاریخ</th>
                  <th>زمان</th>
                  <th>قیمت (ریال)</th>
                  <th>حجم</th>
                  <th>وضعیت</th>
                </tr>
              </thead>
              <tbody>
                {ticks.map((t) => (
                  <tr key={`${t.trade_date}-${t.n_tran}`}>
                    <td>{toPersianDigits(t.n_tran)}</td>
                    <td className="date-cell">{toJalaliDate(t.trade_date)}</td>
                    <td dir="ltr" style={{ textAlign: 'right' }}>
                      {formatHeven(t.h_even)}
                    </td>
                    <td className="strike-cell">{formatPrice(t.price)}</td>
                    <td>{toPersianDigits(t.volume)}</td>
                    <td>
                      <span className={`option-badge ${t.canceled ? 'put' : 'call'}`}>
                        {t.canceled ? 'باطل‌شده' : 'معتبر'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

export default InstrumentDetailPage;
