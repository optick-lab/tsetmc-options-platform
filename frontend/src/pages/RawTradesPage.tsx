import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  formatTradeDateJalali,
  getRawResponses,
  getRawResponseTrades,
  syncTradesFromTsetmc,
  RawResponseItem,
  TradesData,
} from '../lib/rawResponses';
import { toPersianDigits } from '../lib/format';
import './RawTradesPage.css';

const faNum = new Intl.NumberFormat('fa-IR');
const faCurrency = new Intl.NumberFormat('fa-IR', {
  maximumFractionDigits: 0,
});

function instrumentLabel(item: RawResponseItem): string {
  if (item.symbol && item.name) return `${item.symbol} — ${item.name}`;
  if (item.symbol) return item.symbol;
  if (item.name) return item.name;
  if (item.ins_code) return `ابزار ${item.ins_code}`;
  return 'ابزار ناشناس';
}

export function RawTradesPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const insCodeFilter = searchParams.get('ins_code') || '';
  const selectedFromUrl = searchParams.get('id');

  const [responses, setResponses] = useState<RawResponseItem[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(
    selectedFromUrl ? Number(selectedFromUrl) : null
  );
  const [tradesData, setTradesData] = useState<TradesData | null>(null);
  const [query, setQuery] = useState('');
  const [isLoadingResponses, setIsLoadingResponses] = useState(true);
  const [isLoadingTrades, setIsLoadingTrades] = useState(false);
  const [errorResponses, setErrorResponses] = useState<string | null>(null);
  const [errorTrades, setErrorTrades] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    setIsLoadingResponses(true);
    setErrorResponses(null);

    getRawResponses(insCodeFilter || undefined)
      .then(async (items) => {
        let nextItems = Array.isArray(items) ? items : [];
        if (mounted && insCodeFilter) {
          nextItems = await syncTradesFromTsetmc(insCodeFilter);
        }
        if (!mounted) return;
        setResponses(nextItems);
        const preferred =
          (selectedFromUrl && nextItems.find((item) => String(item.id) === selectedFromUrl)?.id) ||
          nextItems[0]?.id ||
          null;
        setSelectedId(preferred);
      })
      .catch((err) => {
        if (!mounted) return;
        const raw = err instanceof Error ? err.message : 'خطا در بارگذاری معاملات';
        const friendly = /tls|timeout|handshake|blocked/i.test(raw)
          ? 'اتصال به بورس برقرار نشد؛ چند ثانیه دیگر دوباره تلاش می‌کنیم.'
          : raw;
        setErrorResponses(friendly);
      })
      .finally(() => {
        if (mounted) setIsLoadingResponses(false);
      });

    return () => {
      mounted = false;
    };
  }, [insCodeFilter]);

  useEffect(() => {
    if (selectedId == null) {
      setTradesData(null);
      return;
    }

    let mounted = true;
    setIsLoadingTrades(true);
    setErrorTrades(null);
    getRawResponseTrades(selectedId)
      .then((data) => {
        if (mounted) setTradesData(data);
      })
      .catch((err) => {
        if (mounted) {
          setErrorTrades(err instanceof Error ? err.message : 'خطا در خواندن ریزمعاملات');
          setTradesData(null);
        }
      })
      .finally(() => {
        if (mounted) setIsLoadingTrades(false);
      });

    return () => {
      mounted = false;
    };
  }, [selectedId]);

  const filtered = useMemo(() => {
    const q = query.trim();
    if (!q) return responses;
    return responses.filter((item) => {
      const hay = `${item.symbol || ''} ${item.name || ''} ${item.ins_code || ''}`;
      return hay.includes(q);
    });
  }, [responses, query]);

  const selected = responses.find((item) => item.id === selectedId) || null;

  const handleSelect = (id: number) => {
    setSelectedId(id);
    const next: Record<string, string> = { id: String(id) };
    if (insCodeFilter) next.ins_code = insCodeFilter;
    setSearchParams(next);
  };

  const clearInstrumentFilter = () => {
    setSearchParams({});
  };

  return (
    <div className="trades-page">
      <div className="page-heading">
        <h1>ریزمعاملات</h1>
        <p>یک روز را انتخاب کن تا قیمت و حجم همان جلسه را ببینی.</p>
      </div>

      {insCodeFilter && (
        <div className="filter-context">
          فقط قرارداد انتخاب‌شده
          <button type="button" className="text-btn" onClick={clearInstrumentFilter}>
            نمایش همه
          </button>
        </div>
      )}

      <div className="trades-layout">
        <aside className="session-list">
          <input
            className="search-input"
            type="search"
            placeholder="جستجوی نماد…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />

          {isLoadingResponses && (
            <div className="panel-note">
              {insCodeFilter ? 'در حال گرفتن آخرین معاملات از بورس…' : 'در حال بارگذاری…'}
            </div>
          )}
          {errorResponses && <div className="panel-note error">{errorResponses}</div>}
          {!isLoadingResponses && !errorResponses && filtered.length === 0 && (
            <div className="panel-note">
              {insCodeFilter
                ? 'برای این قرارداد هنوز معامله‌ای پیدا نشد.'
                : 'هنوز معامله‌ای ذخیره نشده.'}
            </div>
          )}

          <ul>
            {filtered.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  className={`session-item ${selectedId === item.id ? 'selected' : ''}`}
                  onClick={() => handleSelect(item.id)}
                >
                  <span className="session-symbol">{item.symbol || 'بدون نماد'}</span>
                  <span className="session-name">{item.name || 'نام قرارداد در رجیستری نیست'}</span>
                  <span className="session-date">{formatTradeDateJalali(item.trade_date)}</span>
                </button>
              </li>
            ))}
          </ul>
        </aside>

        <section className="session-detail">
          {!selected && !isLoadingResponses && (
            <div className="empty-state">
              {filtered.length === 0
                ? 'هنوز معامله‌ای برای نمایش نیست.'
                : 'یک روز را از فهرست انتخاب کن.'}
            </div>
          )}

          {selected && (
            <>
              <div className="detail-head">
                <div>
                  <h2>{instrumentLabel(selected)}</h2>
                  <p>
                    تاریخ معامله {formatTradeDateJalali(selected.trade_date)}
                    {' · '}
                    دریافت‌شده از TSETMC
                  </p>
                </div>
              </div>

              {isLoadingTrades && <div className="panel-note">در حال استخراج تیک‌ها از پاسخ ذخیره‌شده…</div>}
              {errorTrades && <div className="panel-note error">{errorTrades}</div>}

              {!isLoadingTrades && !errorTrades && tradesData && (
                <>
                  <div className="summary-grid">
                    <div className="summary-card">
                      <span className="summary-label">تعداد معامله معتبر</span>
                      <span className="summary-value highlight">
                        {faNum.format(tradesData.summary.trade_count)}
                      </span>
                    </div>
                    <div className="summary-card">
                      <span className="summary-label">حجم</span>
                      <span className="summary-value">{faNum.format(tradesData.summary.total_volume)}</span>
                    </div>
                    <div className="summary-card">
                      <span className="summary-label">ارزش (ریال)</span>
                      <span className="summary-value">{faCurrency.format(tradesData.summary.total_value)}</span>
                    </div>
                    <div className="summary-card">
                      <span className="summary-label">کمینه / بیشینه</span>
                      <span className="summary-value">
                        {faNum.format(tradesData.summary.min_price)} / {faNum.format(tradesData.summary.max_price)}
                      </span>
                    </div>
                  </div>

                  <div className="trades-card">
                    <table className="trades-table">
                      <thead>
                        <tr>
                          <th>شماره</th>
                          <th>ساعت تهران</th>
                          <th>حجم</th>
                          <th>قیمت (ریال)</th>
                          <th>وضعیت</th>
                        </tr>
                      </thead>
                      <tbody>
                        {tradesData.trades.map((trade) => (
                          <tr key={trade.n_tran} className={trade.canceled ? 'trade-canceled-row' : ''}>
                            <td>{toPersianDigits(trade.n_tran)}</td>
                            <td>{trade.time}</td>
                            <td>{faNum.format(trade.volume)}</td>
                            <td>{faCurrency.format(trade.price)}</td>
                            <td>
                              <span className={`status-badge ${trade.canceled ? 'canceled' : 'valid'}`}>
                                {trade.canceled ? 'باطل' : 'معتبر'}
                              </span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              )}
            </>
          )}
        </section>
      </div>
    </div>
  );
}

export default RawTradesPage;
