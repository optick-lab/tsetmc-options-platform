import { apiFetch } from './api';

export interface IVSmilePoint {
  option_ins_code: string;
  option_symbol: string;
  option_type: 'call' | 'put';
  expiry_date: string;
  days_to_expiry: number;
  spot_price: number;
  strike_price: number;
  option_price: number;
  moneyness: number;
  iv_annual: number;
}

export interface IVSmileResponse {
  underlying_id: number;
  symbol: string;
  trade_date: string;
  spot_price: number;
  expiries: string[];
  points: IVSmilePoint[];
}

export interface IVvsRVPoint {
  trade_date: string;
  mean_iv: number;
  mean_rv: number;
  sample_count: number;
}

export interface IVvsRVSummary {
  sample_days: number;
  mean_iv: number;
  mean_rv: number;
  bias: number;
  mae: number;
  rmse: number;
  correlation: number;
}

export interface IVvsRVResponse {
  underlying_id: number;
  symbol: string;
  summary: IVvsRVSummary;
  series: IVvsRVPoint[];
}

export async function getIVSmile(underlyingId: number): Promise<IVSmileResponse> {
  return apiFetch<IVSmileResponse>(`/research/iv-smile?underlying_id=${underlyingId}`);
}

export async function getIVvsRV(underlyingId: number): Promise<IVvsRVResponse> {
  return apiFetch<IVvsRVResponse>(`/research/iv-vs-rv?underlying_id=${underlyingId}`);
}
