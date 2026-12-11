import { apiFetch } from './api';

export interface RawResponseItem {
  id: number;
  endpoint: string;
  ins_code: string | null;
  symbol: string | null;
  name: string | null;
  http_status: number;
  is_blocked: boolean;
  fetched_at: string;
  body_size: number;
  trade_date: string | null;
}

export interface TradeItem {
  n_tran: number;
  time: string;
  volume: number;
  price: number;
  canceled: boolean;
}

export interface TradeSummary {
  trade_count: number;
  total_volume: number;
  total_value: number;
  min_price: number;
  max_price: number;
  first_price: number;
  last_price: number;
}

export interface TradesData {
  summary: TradeSummary;
  trades: TradeItem[];
}

export async function getRawResponses(insCode?: string): Promise<RawResponseItem[]> {
  const query = insCode ? `?ins_code=${encodeURIComponent(insCode)}` : '';
  const data = await apiFetch<RawResponseItem[] | null>(`/raw-responses${query}`);
  return Array.isArray(data) ? data : [];
}

export async function getRawResponseTrades(id: number): Promise<TradesData> {
  return apiFetch<TradesData>(`/raw-responses/${id}/trades`);
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => {
    window.setTimeout(resolve, ms);
  });
}

export async function syncTradesFromTsetmc(insCode: string): Promise<RawResponseItem[]> {
  let lastError: unknown;
  for (let attempt = 1; attempt <= 3; attempt += 1) {
    try {
      const data = await apiFetch<RawResponseItem[] | null>(
        `/raw-responses/sync?ins_code=${encodeURIComponent(insCode)}`,
        { method: 'POST' }
      );
      return Array.isArray(data) ? data : [];
    } catch (err) {
      lastError = err;
      if (attempt < 3) {
        await sleep(2000 * attempt);
      }
    }
  }
  throw lastError instanceof Error ? lastError : new Error('بورس الان پاسخ نداد');
}

export function formatTradeDateJalali(tradeDateStr?: string | null): string {
  if (!tradeDateStr || tradeDateStr.length !== 8) return '—';
  const year = parseInt(tradeDateStr.slice(0, 4), 10);
  const month = parseInt(tradeDateStr.slice(4, 6), 10) - 1;
  const day = parseInt(tradeDateStr.slice(6, 8), 10);
  const date = new Date(year, month, day);
  return new Intl.DateTimeFormat('fa-IR', {
    calendar: 'persian',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(date);
}
