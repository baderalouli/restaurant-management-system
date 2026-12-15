/** Pure chart scaling helpers (no chart library, unit-tested). */

export function toNumber(value: string | number | null | undefined): number {
  const n = typeof value === 'string' ? Number(value) : value;
  return n === null || n === undefined || Number.isNaN(n) ? 0 : n;
}

/** Maximum of a series, never negative; 0 for an empty/all-zero series. */
export function maxValue(values: (string | number | null | undefined)[]): number {
  return values.reduce<number>((max, v) => Math.max(max, toNumber(v)), 0);
}

/** Bar size as a percentage (0–100) of the series maximum. */
export function barPercent(
  value: string | number | null | undefined,
  max: number,
): number {
  const v = toNumber(value);
  if (max <= 0 || v <= 0) return 0;
  return Math.min(100, (v / max) * 100);
}

/** Percentages for a whole series, scaled against its own maximum. */
export function scaleBars(values: (string | number | null | undefined)[]): number[] {
  const max = maxValue(values);
  return values.map((v) => barPercent(v, max));
}

/** Share of a total as a percentage (0–100); 0 when the total is 0. */
export function percentOfTotal(
  part: string | number | null | undefined,
  total: string | number | null | undefined,
): number {
  const t = toNumber(total);
  const p = toNumber(part);
  if (t <= 0 || p <= 0) return 0;
  return Math.min(100, (p / t) * 100);
}

export function sumValues(values: (string | number | null | undefined)[]): number {
  return values.reduce<number>((sum, v) => sum + toNumber(v), 0);
}
