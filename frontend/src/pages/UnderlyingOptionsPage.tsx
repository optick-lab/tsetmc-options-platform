import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { formatAssetType, formatOptionType, formatPrice, isVisuallyExpired, toJalaliDate, toPersianDigits } from '../lib/format';
import { getUnderlyingOptions, PaginatedOptions, syncExpiredContracts } from '../lib/underlyings';
import './UnderlyingAssetsPage.css';
import './UnderlyingOptionsPage.css';

export function UnderlyingOptionsPage() {
  const navigate = useNavigate();
  const { id } = useParams<{ id: string }>();
  const underlyingId = parseInt(id || '0', 10);

  const [searchParams, setSearchParams] = useSearchParams();
  const pageParam = parseInt(searchParams.get('page') || '1', 10);
  const typeParam = (searchParams.get('type') || '') as 'call' | 'put' | '';
  const statusParam = (searchParams.get('status') || '') as 'active' | 'expired' | '';
  const initialPage = isNaN(pageParam) || pageParam < 1 ? 1 : pageParam;

  const [data, setData] = useState<PaginatedOptions | null>(null);
  const [page, setPage] = useState(initialPage);
  const [pageSize] = useState(40);
  const [optionType, setOptionType] = useState<'call' | 'put' | ''>(typeParam);
  const [status, setStatus] = useState<'active' | 'expired' | ''>(statusParam);
  const [loading, setLoading] = useState(true);
  const [syncingExpired, setSyncingExpired] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const syncParams = (nextPage: number, nextType: string, nextStatus: string) => {
    const next: Record<string, string> = { page: String(nextPage) };
    if (nextType) next.type = nextType;
    if (nextStatus) next.status = nextStatus;
    setSearchParams(next);
  };

  const fetchData = (targetPage: number, targetType: 'call' | 'put' | '', targetStatus: 'active' | 'expired' | '') => {
    if (!underlyingId || underlyingId < 1) {
      setError('شناسه دارایی نامعتبر است');
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);
    getUnderlyingOptions(underlyingId, targetPage, pageSize, targetType, targetStatus)
      .then((res) => {
        setData(res);
        setPage(res.page);
        setLoading(false);
      })
      .catch((err: Error) => {
        setError(err.message || 'خطا در بارگذاری قراردادهای اختیار');
        setLoading(false);
      });
  };

  useEffect(() => {
    fetchData(page, optionType, status);
  }, [underlyingId, page, optionType, status]);

  const handlePageChange = (newPage: number) => {
    setPage(newPage);
    syncParams(newPage, optionType, status);
  };

  const handleTypeFilter = (newType: 'call' | 'put' | '') => {
    setOptionType(newType);
    setPage(1);
    syncParams(1, newType, status);
  };

  const handleStatusFilter = (newStatus: 'active' | 'expired' | '') => {
    setStatus(newStatus);
    setPage(1);
    syncParams(1, optionType, newStatus);
    if (newStatus === 'expired' && underlyingId > 0) {
      setSyncingExpired(true);
      setLoading(true);
      syncExpiredContracts(underlyingId)
        .catch((err: Error) => {
          setError(err.message || 'نتوانستیم قراردادهای منقضی را از بورس بگیریم.');
        })
        .finally(() => {
          setSyncingExpired(false);
          fetchData(1, optionType, 'expired');
        });
    }
  };

  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  const underlying = data?.underlying;
  const titleSymbol = underlying?.symbol || '…';

  return (
    <div className="options-page-container">
      <Link to="/" className="back-link">
        بازگشت به بازار
      </Link>

      <div className="page-heading">
        <h1>{titleSymbol}</h1>
        <p>قرارداد مورد نظرت را انتخاب کن تا معاملات همان روز را ببینی.</p>
      </div>

      {underlying && (
        <div className="underlying-meta-chips">
          <span className="meta-chip">{formatAssetType(underlying.asset_type)}</span>
          <span className="meta-chip highlight">
            {toPersianDigits(underlying.active_options_count)} فعال
          </span>
          <span className="meta-chip">
            {toPersianDigits(underlying.expired_options_count || 0)} منقضی
          </span>
        </div>
      )}

      <div className="filter-bar">
        <button type="button" className={`filter-btn ${status === '' ? 'active' : ''}`} onClick={() => handleStatusFilter('')}>
          همه وضعیت‌ها
        </button>
        <button type="button" className={`filter-btn ${status === 'active' ? 'active' : ''}`} onClick={() => handleStatusFilter('active')}>
          فقط فعال
        </button>
        <button type="button" className={`filter-btn ${status === 'expired' ? 'active' : ''}`} onClick={() => handleStatusFilter('expired')}>
          فقط منقضی
        </button>
        <span className="filter-divider" />
        <button type="button" className={`filter-btn ${optionType === '' ? 'active' : ''}`} onClick={() => handleTypeFilter('')}>
          خرید و فروش
        </button>
        <button type="button" className={`filter-btn ${optionType === 'call' ? 'active' : ''}`} onClick={() => handleTypeFilter('call')}>
          اختیار خرید
        </button>
        <button type="button" className={`filter-btn ${optionType === 'put' ? 'active' : ''}`} onClick={() => handleTypeFilter('put')}>
          اختیار فروش
        </button>
      </div>

      <div className="table-card">
        {error && !loading && (
          <div className="state-container">
            <div className="error-card">
              <span className="error-title">خطا در بارگذاری قراردادها</span>
              <p className="error-message">{error}</p>
              <button type="button" className="btn-primary" onClick={() => fetchData(page, optionType, status)}>
                تلاش مجدد
              </button>
            </div>
          </div>
        )}

        {loading && (
          <div className="empty-state">
            {syncingExpired
              ? 'در حال آوردن قراردادهای منقضی از ۱۴۰۲ به بعد از بورس… این کار ممکن است حدود یک دقیقه طول بکشد.'
              : 'در حال خواندن قراردادها…'}
          </div>
        )}

        {!loading && !error && data && data.items.length === 0 && (
          <div className="empty-state">
            <p>
              {status === 'expired'
                ? 'برای این نماد هنوز قرارداد منقضی از ۱۴۰۲ پیدا نشد. دوباره «فقط منقضی» را بزن.'
                : 'قراردادی با این فیلتر پیدا نشد.'}
            </p>
          </div>
        )}

        {!loading && !error && data && data.items.length > 0 && (
          <>
            <div className="table-wrapper">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>نماد</th>
                    <th>شرح قرارداد</th>
                    <th>نوع</th>
                    <th>اعمال (ریال)</th>
                    <th>سررسید</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((opt) => {
                    const expired = isVisuallyExpired(opt.end_date, opt.is_active);
                    return (
                    <tr
                      key={opt.id}
                      className={`clickable-row ${expired ? 'expired-option-row' : ''}`}
                      onClick={() => navigate(`/trades?ins_code=${opt.ins_code}`)}
                    >
                      <td className="symbol-cell">
                        <span className={expired ? 'expired-strike-text' : ''}>{opt.symbol}</span>
                        {expired && <span className="expired-badge">منقضی</span>}
                      </td>
                      <td className={expired ? 'expired-strike-text' : ''}>
                        {opt.name || '—'}
                      </td>
                      <td>
                        <span className={`option-badge ${opt.option_type}`}>
                          {formatOptionType(opt.option_type)}
                        </span>
                      </td>
                      <td className="strike-cell">{formatPrice(opt.strike_price)}</td>
                      <td className="date-cell">{toJalaliDate(opt.end_date)}</td>
                      <td className="row-hint">ریزمعاملات</td>
                    </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="pagination-bar">
              <span className="pagination-info">
                {toPersianDigits(data.total)} قرارداد · صفحه {toPersianDigits(data.page)} از {toPersianDigits(totalPages)}
              </span>
              <div className="pagination-actions">
                <button
                  type="button"
                  className="btn-secondary"
                  disabled={data.page <= 1 || loading}
                  onClick={() => handlePageChange(Math.max(1, page - 1))}
                >
                  قبلی
                </button>
                <button
                  type="button"
                  className="btn-secondary"
                  disabled={data.page >= totalPages || loading}
                  onClick={() => handlePageChange(page + 1)}
                >
                  بعدی
                </button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

export default UnderlyingOptionsPage;
