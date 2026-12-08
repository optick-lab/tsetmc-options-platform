import { useEffect, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { formatAssetType, formatOptionType, formatPrice, toJalaliDate, toPersianDigits } from '../lib/format';
import { getUnderlyingOptions, PaginatedOptions } from '../lib/underlyings';
import './UnderlyingAssetsPage.css';
import './UnderlyingOptionsPage.css';

export function UnderlyingOptionsPage() {
  const { id } = useParams<{ id: string }>();
  const underlyingId = parseInt(id || '0', 10);

  const [searchParams, setSearchParams] = useSearchParams();
  const pageParam = parseInt(searchParams.get('page') || '1', 10);
  const typeParam = (searchParams.get('type') || '') as 'call' | 'put' | '';

  const initialPage = isNaN(pageParam) || pageParam < 1 ? 1 : pageParam;

  const [data, setData] = useState<PaginatedOptions | null>(null);
  const [page, setPage] = useState<number>(initialPage);
  const [pageSize] = useState<number>(20);
  const [optionType, setOptionType] = useState<'call' | 'put' | ''>(typeParam);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchData = (targetPage: number, targetType: 'call' | 'put' | '') => {
    if (!underlyingId || underlyingId < 1) {
      setError('شناسه دارایی نامعتبر است');
      setLoading(false);
      return;
    }

    setLoading(true);
    setError(null);
    getUnderlyingOptions(underlyingId, targetPage, pageSize, targetType)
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
    fetchData(page, optionType);
  }, [underlyingId, page, optionType]);

  const handlePageChange = (newPage: number) => {
    setPage(newPage);
    const newParams: Record<string, string> = { page: String(newPage) };
    if (optionType) newParams.type = optionType;
    setSearchParams(newParams);
  };

  const handleTypeFilter = (newType: 'call' | 'put' | '') => {
    setOptionType(newType);
    setPage(1);
    const newParams: Record<string, string> = { page: '1' };
    if (newType) newParams.type = newType;
    setSearchParams(newParams);
  };

  const totalPages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;
  const underlying = data?.underlying;

  return (
    <div className="options-page-container">
      {/* Header & Meta Card */}
      <div className="options-header-card">
        <Link to="/underlyings" className="back-link">
          <span>→</span>
          <span>بازگشت به فهرست دارایی‌های پایه</span>
        </Link>

        <div className="options-header-main">
          <div className="options-title-group">
            <h1>
              قراردادهای اختیار معامله {underlying ? underlying.symbol : ''}
            </h1>
            {underlying?.name && (
              <p className="subtitle">{underlying.name}</p>
            )}
          </div>

          {underlying && (
            <div className="underlying-meta-chips">
              <span className="meta-chip">
                نوع: {formatAssetType(underlying.asset_type)}
              </span>
              <span className="meta-chip code" dir="ltr">
                insCode: {underlying.ins_code || '—'}
              </span>
              <span className="meta-chip highlight">
                {toPersianDigits(underlying.active_options_count)} قرارداد فعال
              </span>
            </div>
          )}
        </div>

        {/* Filter Bar */}
        <div className="filter-bar">
          <button
            type="button"
            className={`filter-btn ${optionType === '' ? 'active' : ''}`}
            onClick={() => handleTypeFilter('')}
          >
            همه قراردادها
          </button>
          <button
            type="button"
            className={`filter-btn ${optionType === 'call' ? 'active' : ''}`}
            onClick={() => handleTypeFilter('call')}
          >
            اختیار خرید (Call)
          </button>
          <button
            type="button"
            className={`filter-btn ${optionType === 'put' ? 'active' : ''}`}
            onClick={() => handleTypeFilter('put')}
          >
            اختیار فروش (Put)
          </button>
        </div>
      </div>

      {/* Table Card */}
      <div className="table-card">
        {error && !loading && (
          <div className="state-container">
            <div className="error-card">
              <span className="error-title">خطا در بارگذاری قراردادها</span>
              <p className="error-message">{error}</p>
              <button
                type="button"
                className="btn-primary"
                onClick={() => fetchData(page, optionType)}
              >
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
                  <th>نماد اختیار</th>
                  <th>نام قرارداد</th>
                  <th>نوع</th>
                  <th>قیمت اعمال (ریال)</th>
                  <th>سررسید (شمسی)</th>
                  <th>اندازه قرارداد</th>
                  <th>شناسه ابزار</th>
                </tr>
              </thead>
              <tbody>
                {Array.from({ length: 8 }).map((_, index) => (
                  <tr key={index} className="skeleton-row">
                    <td><div className="skeleton-line skeleton-w-sm" /></td>
                    <td><div className="skeleton-line skeleton-w-md" /></td>
                    <td><div className="skeleton-pill" /></td>
                    <td><div className="skeleton-line skeleton-w-sm" /></td>
                    <td><div className="skeleton-line skeleton-w-sm" /></td>
                    <td><div className="skeleton-line skeleton-w-sm" /></td>
                    <td><div className="skeleton-line skeleton-w-md" /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {!loading && !error && data && data.items.length === 0 && (
          <div className="empty-state">
            <p>هیچ قرارداد اختیاری با این مشخصات یافت نشد.</p>
          </div>
        )}

        {!loading && !error && data && data.items.length > 0 && (
          <>
            <div className="table-wrapper">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>نماد اختیار</th>
                    <th>نام کامل قرارداد</th>
                    <th>نوع</th>
                    <th>قیمت اعمال (ریال)</th>
                    <th>سررسید (شمسی)</th>
                    <th>اندازه قرارداد</th>
                    <th>شناسه ابزار (insCode)</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((opt) => (
                    <tr key={opt.id} className={!opt.is_active ? 'expired-option-row' : ''}>
                      <td className="symbol-cell">
                        <span className={!opt.is_active ? 'expired-strike-text' : ''}>
                          {opt.symbol}
                        </span>
                        {!opt.is_active && (
                          <span className="expired-badge">منقضی</span>
                        )}
                      </td>
                      <td className={!opt.is_active ? 'expired-strike-text' : ''}>
                        {opt.name || '—'}
                      </td>
                      <td>
                        <span className={`option-badge ${opt.option_type}`}>
                          {formatOptionType(opt.option_type)}
                        </span>
                      </td>
                      <td className="strike-cell">
                        {formatPrice(opt.strike_price)}
                      </td>
                      <td className="date-cell">
                        {toJalaliDate(opt.end_date)}
                      </td>
                      <td>{toPersianDigits(opt.contract_size)}</td>
                      <td className="code-cell" dir="ltr">
                        {opt.ins_code}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="pagination-bar">
              <span className="pagination-info">
                صفحه {toPersianDigits(data.page)} از {toPersianDigits(totalPages)} (مجموع {toPersianDigits(data.total)} قرارداد)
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
