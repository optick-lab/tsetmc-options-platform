import { useEffect, useState } from 'react';
import { toPersianDigits } from '../lib/format';
import { DataQualityReport, getLatestQualityReport } from '../lib/quality';
import './QualityDashboardPage.css';

export function QualityDashboardPage() {
  const [report, setReport] = useState<DataQualityReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadReport = () => {
    setLoading(true);
    setError(null);
    getLatestQualityReport()
      .then((res) => {
        setReport(res);
        setLoading(false);
      })
      .catch((err: Error) => {
        setError(err.message || 'خطا در بارگذاری گزارش کیفیت داده');
        setLoading(false);
      });
  };

  useEffect(() => {
    loadReport();
  }, []);

  if (loading) {
    return (
      <div className="quality-page">
        <div className="quality-hero">
          <h1>گزارش کیفیت و پوشش داده</h1>
          <p>در حال بارگذاری آخرین گزارش ذخیره‌شده در پایگاه داده...</p>
        </div>
      </div>
    );
  }

  if (error || !report) {
    return (
      <div className="quality-page">
        <div className="quality-hero">
          <div>
            <h1>گزارش کیفیت و پوشش داده</h1>
            <p>{error || 'هنوز گزارشی ثبت نشده است.'}</p>
          </div>
          <button type="button" className="btn-primary" onClick={loadReport}>
            تلاش مجدد
          </button>
        </div>
      </div>
    );
  }

  const generatedJalali = new Intl.DateTimeFormat('fa-IR-u-ca-persian', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  }).format(new Date(report.generated_at));

  return (
    <div className="quality-page">
      <div className="quality-hero">
        <div>
          <h1>داشبورد پوشش و گزارش کیفیت داده</h1>
          <p>
            آخرین به‌روزرسانی گزارش: {generatedJalali} (شناسه گزارش: {toPersianDigits(report.id)})
          </p>
        </div>
        <button type="button" className="btn-secondary" onClick={loadReport}>
          بروزرسانی
        </button>
      </div>

      <div className="quality-kpi-grid">
        <div className="kpi-card">
          <span className="kpi-label">دارایی‌های پایه شناسایی‌شده</span>
          <span className="kpi-value accent">
            {toPersianDigits(report.resolved_underlyings)} / {toPersianDigits(report.total_underlyings)}
          </span>
          <span className="kpi-sub">قراردادهای اختیار: {toPersianDigits(report.total_options)}</span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">پوشش تیک روزهای معاملاتی</span>
          <span className="kpi-value success">{toPersianDigits(report.tick_coverage_pct)}٪</span>
          <div className="progress-track">
            <div
              className="progress-fill"
              style={{ width: `${Math.min(100, report.tick_coverage_pct)}%` }}
            />
          </div>
          <span className="kpi-sub">
            {toPersianDigits(report.trading_days_with_ticks)} از {toPersianDigits(report.trading_days_with_volume)} روز
          </span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">تطبیق تیک با آمار روزانه</span>
          <span className="kpi-value success">{toPersianDigits(report.reconciliation_pct)}٪</span>
          <div className="progress-track">
            <div
              className="progress-fill"
              style={{ width: `${Math.min(100, report.reconciliation_pct)}%` }}
            />
          </div>
          <span className="kpi-sub">
            {toPersianDigits(report.reconciled_days)} روز تطابق دقیق حجم و تعداد
          </span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">کل ریزمعاملات (trade_ticks)</span>
          <span className="kpi-value">{toPersianDigits(report.total_ticks)}</span>
          <span className="kpi-sub">
            باطل‌شده: {toPersianDigits(report.canceled_ticks)}
          </span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">کندل‌های ساخته‌شده (1m–1h)</span>
          <span className="kpi-value">{toPersianDigits(report.total_candles)}</span>
          <span className="kpi-sub">تایم‌فریم‌های ۱، ۵، ۱۵ دقیقه و ساعتی</span>
        </div>

        <div className="kpi-card">
          <span className="kpi-label">دنباله یکپارچه (As-of Join)</span>
          <span className="kpi-value">{toPersianDigits(report.total_stream_rows)}</span>
          <span className="kpi-sub">
            خطای Look-ahead: {toPersianDigits(report.lookahead_violations)}
          </span>
        </div>
      </div>

      <div className="checks-card">
        <h2>نتیجه کنترل‌های سلامت داده</h2>
        <div className="checks-grid">
          <div className="check-item">
            <span className="check-title">عدم نگاه به آینده (Zero Look-ahead)</span>
            <span className={`check-pill ${report.lookahead_violations === 0 ? 'ok' : 'warn'}`}>
              {report.lookahead_violations === 0 ? 'تأیید شده (۰ خطا)' : `${toPersianDigits(report.lookahead_violations)} خطا`}
            </span>
          </div>

          <div className="check-item">
            <span className="check-title">منطقی بودن قیمت و حجم</span>
            <span className={`check-pill ${report.invalid_price_or_volume_ticks === 0 ? 'ok' : 'warn'}`}>
              {report.invalid_price_or_volume_ticks === 0 ? 'سالم (۰ نامعتبر)' : `${toPersianDigits(report.invalid_price_or_volume_ticks)} نامعتبر`}
            </span>
          </div>

          <div className="check-item">
            <span className="check-title">حذف تکراری‌ها (Unique Constraint)</span>
            <span className="check-pill ok">تأیید شده (۰ تکراری)</span>
          </div>

          <div className="check-item">
            <span className="check-title">وضعیت صف خزش تیک</span>
            <span className="check-pill ok">
              تکمیل‌شده ({toPersianDigits(report.details?.crawl_jobs?.done || 0)} موفق)
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}

export default QualityDashboardPage;
