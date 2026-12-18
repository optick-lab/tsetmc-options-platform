import { apiFetch } from './api';

export interface DailyPriceItem {
  ins_code: string;
  trade_date: string;
  p_closing: number | null;
  p_dr_cot_val: number | null;
  price_first: number | null;
  price_min: number | null;
  price_max: number | null;
  price_yesterday: number | null;
  z_tot_tran: number;
  q_tot_tran_5j: number;
  q_tot_cap: number;
}

export interface CandleItem {
  ins_code: string;
  timeframe: '1m' | '5m' | '15m' | '1h';
  bucket_start_utc: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  trade_count: number;
}

export interface TickItem {
  ins_code: string;
  trade_date: string;
  n_tran: number;
  h_even: number;
  ts_utc: string;
  volume: number;
  price: number;
  canceled: boolean;
}

export async function getInstrumentDaily(
  insCode: string,
  limit: number = 120
): Promise<DailyPriceItem[]> {
  return apiFetch<DailyPriceItem[]>(`/instruments/${insCode}/daily?limit=${limit}`);
}

export async function getInstrumentCandles(
  insCode: string,
  timeframe: '1m' | '5m' | '15m' | '1h' = '5m',
  limit: number = 120
): Promise<CandleItem[]> {
  return apiFetch<CandleItem[]>(
    `/instruments/${insCode}/candles?timeframe=${timeframe}&limit=${limit}`
  );
}

export async function getInstrumentTicks(
  insCode: string,
  date?: string,
  limit: number = 200
): Promise<TickItem[]> {
  let url = `/instruments/${insCode}/ticks?limit=${limit}`;
  if (date) {
    url += `&date=${date}`;
  }
  return apiFetch<TickItem[]>(url);
}
