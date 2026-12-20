/** Raqamlar: "14 560", "1,81" (server bilan bir xil ko'rinish). */
export function fmtNum(n: number | null | undefined, digits?: number): string {
  if (n === null || n === undefined || Number.isNaN(n)) return '—';
  const d = digits ?? (Math.abs(n) >= 100 || Number.isInteger(n) ? 0 : 2);
  const fixed = Number(n).toFixed(d);
  const [int, frac] = fixed.split('.');
  const sign = int.startsWith('-') ? '-' : '';
  const body = sign ? int.slice(1) : int;
  const grouped = body.replace(/\B(?=(\d{3})+(?!\d))/g, ' ');
  return sign + grouped + (frac && Number(frac) !== 0 ? ',' + frac : '');
}

export function fmtMoney(n: number | null | undefined, lang: string): string {
  if (n === null || n === undefined || Number.isNaN(n)) return '—';
  return `${fmtNum(n, n >= 100 ? 0 : 2)} ${lang === 'ru' ? 'сум' : "so'm"}`;
}

export function fmtDate(s: string | null | undefined): string {
  if (!s) return '—';
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s);
  return m ? `${m[3]}.${m[2]}.${m[1]}` : s;
}

/** Foydalanuvchi kiritgan "1 500 000" -> 1500000 */
export function parseNum(s: string): number | null {
  const t = s.replace(/[\s ']/g, '').replace(',', '.');
  if (!t) return null;
  const v = Number(t);
  return Number.isFinite(v) ? v : null;
}
