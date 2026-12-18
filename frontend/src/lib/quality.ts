import { apiFetch } from './api';

export interface DataQualityReport {
  id: number;
  generated_at: string;
  total_underlyings: number;
  resolved_underlyings: number;
  total_options: number;
  active_options: number;
  expired_options: number;
  total_daily_rows: number;
  trading_days_with_volume: number;
  trading_days_with_ticks: number;
  tick_coverage_pct: number;
  reconciled_days: number;
  reconciliation_pct: number;
  total_ticks: number;
  canceled_ticks: number;
  invalid_price_or_volume_ticks: number;
  total_candles: number;
  total_stream_rows: number;
  lookahead_violations: number;
  details: {
    crawl_jobs?: Record<string, number>;
    stream_matched_rows?: number;
    stream_match_pct?: number;
    duplicate_ticks?: number;
  };
}

export async function getLatestQualityReport(): Promise<DataQualityReport> {
  return apiFetch<DataQualityReport>('/quality/latest');
}
