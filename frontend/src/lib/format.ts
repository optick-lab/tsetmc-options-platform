const persianNumberFormatter = new Intl.NumberFormat('fa-IR');
const persianCurrencyFormatter = new Intl.NumberFormat('fa-IR', {
  maximumFractionDigits: 0,
});

/**
 * Format a number into Persian digits using Intl.NumberFormat('fa-IR').
 */
export function toPersianDigits(value: number | string): string {
  const num = typeof value === 'string' ? Number(value) : value;
  if (isNaN(num)) {
    return String(value);
  }
  return persianNumberFormatter.format(num);
}

/**
 * Format currency or price with thousands separators in Persian digits.
 */
export function formatPrice(value: number | string): string {
  const num = typeof value === 'string' ? Number(value) : value;
  if (isNaN(num)) {
    return String(value);
  }
  return persianCurrencyFormatter.format(num);
}

/**
 * Persian labels for underlying asset types.
 */
export const ASSET_TYPE_PERSIAN_LABELS: Record<string, string> = {
  stock: 'سهم',
  etf: 'صندوق ETF',
  fund: 'صندوق',
};

/**
 * Returns Persian label for a given asset_type.
 */
export function formatAssetType(assetType: string): string {
  const normalized = (assetType || '').toLowerCase();
  return ASSET_TYPE_PERSIAN_LABELS[normalized] || assetType;
}

/**
 * Converts ISO/Gregorian date (YYYY-MM-DD) to Jalali/Persian date (YYYY/MM/DD) in Persian digits.
 */
export function toJalaliDate(dateStr: string | null | undefined): string {
  if (!dateStr) return '—';
  try {
    const cleanStr = dateStr.includes('T') ? dateStr : `${dateStr}T12:00:00Z`;
    const d = new Date(cleanStr);
    if (isNaN(d.getTime())) return dateStr;
    return new Intl.DateTimeFormat('fa-IR-u-ca-persian', {
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    }).format(d);
  } catch {
    return dateStr;
  }
}

/**
 * Returns Persian human-readable title for option type.
 */
export function formatOptionType(type: string): string {
  const lower = (type || '').toLowerCase();
  if (lower === 'call') return 'اختیار خرید';
  if (lower === 'put') return 'اختیار فروش';
  return type;
}

/** Display name only when it adds information beyond the ticker. */
export function distinctName(symbol: string, name?: string | null): string | null {
  if (!name) return null;
  if (name.replace(/\s+/g, '') === symbol.replace(/\s+/g, '')) return null;
  return name;
}

export function isVisuallyExpired(endDate: string, isActive: boolean): boolean {
  if (!isActive) return true;
  if (!endDate) return false;
  const parsed = new Date(`${endDate}T12:00:00Z`);
  if (isNaN(parsed.getTime())) return false;
  return parsed.getTime() < Date.now();
}
