import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { formatAssetType, toJalaliDate, toPersianDigits } from '../lib/format';
import { getUnderlyings, PaginatedUnderlyings, UnderlyingItem } from '../lib/underlyings';
import './UnderlyingAssetsPage.css';

type AssetTypeFilter = '' | 'stock' | 'fund' | 'etf';

const TYPE_ORDER: Array<'stock' | 'fund' | 'etf'> = ['stock', 'fund', 'etf'];

function hasExpiry(item: UnderlyingItem, date: string): boolean {
  return (item.active_expiry_dates || []).includes(date) || item.nearest_expiry === date;
}

function MarketCard({ item, onOpen }: { item: UnderlyingItem; onOpen: () => void }) {
  const muted = item.active_options_count <= 0;
  return (
    <button type="button" className={`market-card ${muted ? 'is-muted' : ''}`} onClick={onOpen}>
      <div className="market-card-top">
        <span className="market-card-symbol">{item.symbol}</span>
        <div className="market-card-count">
          <span className="market-card-count-num">{toPersianDigits(item.active_options_count)}</span>
          <span className="market-card-count-label">قرارداد فعال</span>
        </div>
      </div>
      <div className="market-card-rows">
        <div className="market-card-row">
          <span>اختیار خرید / فروش</span>
          <span>
            <bdi dir="ltr">
              {toPersianDigits(item.calls_count || 0)} / {toPersianDigits(item.puts_count || 0)}
            </bdi>
          </span>
        </div>
        <div className="market-card-row">
          <span>تعداد سررسید</span>
          <span>{toPersianDigits(item.expiries_count || 0)}</span>
        </div>
        <div className="market-card-row">
          <span>نزدیک‌ترین سررسید</span>
          <span>
            {item.nearest_expiry ? <bdi dir="ltr">{toJalaliDate(item.nearest_expiry)}</bdi> : '—'}
          </span>
        </div>
      </div>
    </button>
  );
}

export function UnderlyingAssetsPage() {
  const navigate = useNavigate();
  const [data, setData] = useState<PaginatedUnderlyings | null>(null);
  const [query, setQuery] = useState('');
  const [typeFilter, setTypeFilter] = useState<AssetTypeFilter>('');
  const [selectedExpiry, setSelectedExpiry] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchData = () => {
    setLoading(true);
    setError(null);
    getUnderlyings(1, 100)
      .then((res) => {
        setData(res);
        setLoading(false);
      })
      .catch((err: Error) => {
        setError(err.message || 'خطا در برقراری ارتباط با سرور');
        setLoading(false);
      });
  };

  useEffect(() => {
    fetchData();
  }, []);

  const items = data?.items ?? [];

  const typeCounts = useMemo(() => {
    const counts: Record<string, number> = { stock: 0, fund: 0, etf: 0 };
    for (const item of items) {
      const key = item.asset_type.toLowerCase();
      counts[key] = (counts[key] || 0) + 1;
    }
    return counts;
  }, [items]);

  const totalActive = useMemo(
    () => items.reduce((sum, item) => sum + (item.active_options_count || 0), 0),
    [items]
  );

  const upcoming = useMemo(() => {
    const byDate = new Map<string, Set<number>>();
    for (const item of items) {
      for (const date of item.active_expiry_dates || []) {
        if (!byDate.has(date)) byDate.set(date, new Set());
        byDate.get(date)!.add(item.id);
      }
    }
    return [...byDate.entries()]
      .sort((a, b) => a[0].localeCompare(b[0]))
      .slice(0, 3)
      .map(([date, ids]) => ({ date, underlyings: ids.size }));
  }, [items]);

  const nearestMarket = upcoming[0]?.date;

  const filtered = useMemo(() => {
    const q = query.trim();
    return items
      .filter((item) => {
        if (typeFilter && item.asset_type.toLowerCase() !== typeFilter) return false;
        if (q && !item.symbol.includes(q) && !(item.name && item.name.includes(q))) return false;
        if (selectedExpiry && !hasExpiry(item, selectedExpiry)) return false;
        return true;
      })
      .sort((a, b) => {
        const delta = b.active_options_count - a.active_options_count;
        if (delta !== 0) return delta;
        return a.symbol.localeCompare(b.symbol, 'fa');
      });
  }, [items, query, typeFilter, selectedExpiry]);

  const grouped = useMemo(() => {
    return TYPE_ORDER.map((type) => ({
      type,
      items: filtered.filter((item) => item.asset_type.toLowerCase() === type),
    })).filter((group) => group.items.length > 0);
  }, [filtered]);

  return (
    <div className="market-page">
      <div className="page-heading">
        <h1>بازار اختیار</h1>
        <p>یک نماد را انتخاب کن.</p>
      </div>

      <section className="kpi-grid" aria-label="خلاصه بازار">
        <article className="kpi-card kpi-navy">
          <span>تعداد دارایی‌های پایه</span>
          <strong>{loading ? '…' : toPersianDigits(data?.total ?? 0)}</strong>
        </article>
        <article className="kpi-card kpi-orange">
          <span>کل قراردادهای فعال</span>
          <strong>{loading ? '…' : toPersianDigits(totalActive)}</strong>
        </article>
        <article className="kpi-card kpi-green">
          <span>نزدیک‌ترین سررسید بازار</span>
          <strong>
            {loading ? '…' : nearestMarket ? <bdi dir="ltr">{toJalaliDate(nearestMarket)}</bdi> : '—'}
          </strong>
        </article>
        <article className="kpi-card kpi-indigo">
          <span>منبع داده</span>
          <strong className="kpi-mono">TSETMC</strong>
        </article>
      </section>

      <section className="market-toolbar">
        <div className="search-wrap">
          <input
            className="search-input"
            type="search"
            placeholder="جستجوی نماد..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <div className="type-chips">
          <button
            type="button"
            className={`filter-chip ${typeFilter === '' ? 'active' : ''}`}
            onClick={() => setTypeFilter('')}
          >
            همه {toPersianDigits(items.length)}
          </button>
          {TYPE_ORDER.map((type) => (
            <button
              key={type}
              type="button"
              className={`filter-chip ${typeFilter === type ? 'active' : ''}`}
              onClick={() => setTypeFilter(type)}
            >
              {formatAssetType(type)} {toPersianDigits(typeCounts[type] || 0)}
            </button>
          ))}
        </div>
      </section>

      <section className="expiry-timeline" aria-label="سررسیدهای پیش رو">
        <div className="expiry-label">
          <span className="expiry-cal" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8">
              <rect x="3" y="5" width="18" height="16" rx="2" />
              <path d="M8 3v4M16 3v4M3 10h18" />
            </svg>
          </span>
          سررسیدهای پیش‌رو
        </div>
        {loading && <div className="expiry-state">در حال خواندن سررسیدها…</div>}
        {!loading && upcoming.length === 0 && <div className="expiry-state">سررسید فعالی در پیش نیست.</div>}
        {!loading && upcoming.length > 0 && (
          <div className="expiry-line">
            {upcoming.map((row, index) => {
              const active = selectedExpiry === row.date;
              return (
                <button
                  key={row.date}
                  type="button"
                  className={`expiry-node tone-${index} ${active ? 'active' : ''}`}
                  onClick={() => setSelectedExpiry(active ? null : row.date)}
                >
                  <span className="expiry-dot" />
                  <span className="expiry-date">
                    <bdi dir="ltr">{toJalaliDate(row.date)}</bdi>
                  </span>
                  <span className="expiry-meta">{toPersianDigits(row.underlyings)} دارایی پایه</span>
                </button>
              );
            })}
          </div>
        )}
      </section>

      {error && !loading && (
        <div className="state-container">
          <div className="error-card">
            <span className="error-title">خطا در بارگذاری اطلاعات</span>
            <p className="error-message">{error}</p>
            <button type="button" className="btn-primary" onClick={fetchData}>
              تلاش مجدد
            </button>
          </div>
        </div>
      )}

      {loading && (
        <div className="market-grid">
          {Array.from({ length: 10 }).map((_, index) => (
            <div key={index} className="market-card skeleton-card" />
          ))}
        </div>
      )}

      {!loading && !error && grouped.length === 0 && (
        <div className="empty-state">
          <p>نمادی با این فیلتر پیدا نشد.</p>
        </div>
      )}

      {!loading &&
        !error &&
        grouped.map((group) => (
          <section key={group.type} className={`type-section type-${group.type}`}>
            <div className="type-section-head">
              {formatAssetType(group.type)} — {toPersianDigits(group.items.length)} دارایی پایه
            </div>
            <div className="market-grid">
              {group.items.map((item) => (
                <MarketCard
                  key={item.id}
                  item={item}
                  onOpen={() => navigate(`/underlyings/${item.id}/options`)}
                />
              ))}
            </div>
          </section>
        ))}
    </div>
  );
}

export default UnderlyingAssetsPage;
