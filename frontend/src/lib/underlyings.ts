import { apiFetch } from './api';

export interface UnderlyingItem {
  id: number;
  symbol: string;
  name?: string | null;
  ins_code: string | null;
  asset_type: 'stock' | 'etf' | 'fund' | string;
  active_options_count: number;
  expired_options_count: number;
  calls_count: number;
  puts_count: number;
  expiries_count: number;
  nearest_expiry: string | null;
  active_expiry_dates: string[];
}

export interface PaginatedUnderlyings {
  items: UnderlyingItem[];
  page: number;
  page_size: number;
  total: number;
}

export interface OptionContractItem {
  id: number;
  ins_code: string;
  symbol: string;
  name?: string | null;
  underlying_id: number;
  option_type: 'call' | 'put';
  strike_price: number;
  begin_date?: string | null;
  end_date: string;
  contract_size: number;
  is_active: boolean;
}

export interface PaginatedOptions {
  underlying: UnderlyingItem;
  items: OptionContractItem[];
  page: number;
  page_size: number;
  total: number;
}

export async function getUnderlyings(
  page: number = 1,
  pageSize: number = 10
): Promise<PaginatedUnderlyings> {
  return apiFetch<PaginatedUnderlyings>(
    `/underlyings?page=${page}&page_size=${pageSize}`
  );
}

export async function getUnderlyingOptions(
  underlyingId: number,
  page: number = 1,
  pageSize: number = 20,
  optionType?: 'call' | 'put' | '',
  status?: 'active' | 'expired' | ''
): Promise<PaginatedOptions> {
  let url = `/underlyings/${underlyingId}/options?page=${page}&page_size=${pageSize}`;
  if (optionType) {
    url += `&type=${optionType}`;
  }
  if (status) {
    url += `&status=${status}`;
  }
  return apiFetch<PaginatedOptions>(url);
}

export async function syncExpiredContracts(underlyingId: number): Promise<number> {
  const data = await apiFetch<{ upserted: number }>(
    `/underlyings/${underlyingId}/sync-expired`,
    { method: 'POST' }
  );
  return data?.upserted ?? 0;
}
