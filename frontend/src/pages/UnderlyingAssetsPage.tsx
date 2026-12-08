import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { distinctName, formatAssetType, toPersianDigits } from '../lib/format';
import { getUnderlyings, PaginatedUnderlyings } from '../lib/underlyings';
import './UnderlyingAssetsPage.css';

export function UnderlyingAssetsPage() {
  const navigate = useNavigate();
  const [data, setData] = useState<PaginatedUnderlyings | null>(null);
  const [query, setQuery] = useState('');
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

  const filtered = useMemo(() => {
    const items = data?.items ?? [];
    const q = query.trim();
    if (!q) return items;
    return items.filter(
      (item) =>
        item.symbol.includes(q) ||
        (item.name && item.name.includes(q))
    );
  }, [data, query]);

  const totals = useMemo(() => {
    const items = data?.items ?? [];
    return {
      assets: items.length,
      active: items.reduce((sum, item) => sum + item.active_options_count, 0),
      expired: items.reduce((sum, item) => sum + (item.expired_options_count || 0), 0),
    };
  }, [data]);

  return (
    <div>
      <div className="page-heading">
        <h1>بازار اختیار روی ۲۵ دارایی پایه</h1>
        <p>
          فهرست واقعی نمادهای بورس تهران که قرارداد اختیار روی آن‌ها معامله می‌شود.
          روی هر ردیف بزنید تا قراردادهای فعال و منقضی همان نماد را ببینید.
        </p>
      </div>

      <div className="toolbar-row">
        <input
          className="search-input"
          type="search"
          placeholder="جستجوی نماد یا نام شرکت…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <div className="stat-pills">
          <span className="stat-pill">{toPersianDigits(totals.assets)} نماد</span>
          <span className="stat-pill accent">{toPersianDigits(totals.active)} فعال</span>
          <span className="stat-pill muted">{toPersianDigits(totals.expired)} منقضی</span>
        </div>
      </div>

      <div className="table-card">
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
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>نماد و نام</th>
                  <th>نوع</th>
                  <th>فعال</th>
                  <th>منقضی</th>
                </tr>
              </thead>
              <tbody>
                {Array.from({ length: 8 }).map((_, index) => (
                  <tr key={index} className="skeleton-row">
                    <td><div className="skeleton-line skeleton-w-md" /></td>
                    <td><div className="skeleton-pill" /></td>
                    <td><div className="skeleton-line skeleton-w-sm" /></td>
                    <td><div className="skeleton-line skeleton-w-sm" /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {!loading && !error && filtered.length === 0 && (
          <div className="empty-state">
            <p>نمادی با این جستجو پیدا نشد.</p>
          </div>
        )}

        {!loading && !error && filtered.length > 0 && (
          <div className="table-wrapper">
            <table className="data-table">
              <thead>
                <tr>
                  <th>نماد و نام</th>
                  <th>نوع</th>
                  <th>قرارداد فعال</th>
                  <th>منقضی از ۱۴۰۲</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((item) => (
                  <tr
                    key={item.id}
                    className="clickable-row"
                    onClick={() => navigate(`/underlyings/${item.id}/options`)}
                  >
                    <td className="symbol-cell">
                      <span>{item.symbol}</span>
                      {distinctName(item.symbol, item.name) && (
                        <span className="name-subtext">{distinctName(item.symbol, item.name)}</span>
                      )}
                    </td>
                    <td>
                      <span className={`type-badge ${item.asset_type.toLowerCase()}`}>
                        {formatAssetType(item.asset_type)}
                      </span>
                    </td>
                    <td>
                      <span className={`count-plain ${item.active_options_count > 0 ? 'has' : ''}`}>
                        {toPersianDigits(item.active_options_count)}
                      </span>
                    </td>
                    <td>
                      <span className={`count-plain ${(item.expired_options_count || 0) > 0 ? 'expired' : ''}`}>
                        {toPersianDigits(item.expired_options_count || 0)}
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

export default UnderlyingAssetsPage;
