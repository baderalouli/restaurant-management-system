import { describe, expect, it } from 'vitest';
import { barPercent, maxValue, percentOfTotal, scaleBars, sumValues } from '../charts';

describe('charts helpers', () => {
  it('computes the maximum, ignoring invalid and negative values', () => {
    expect(maxValue([10, '25.5', 3])).toBe(25.5);
    expect(maxValue([])).toBe(0);
    expect(maxValue([0, -5, 'abc', null, undefined])).toBe(0);
  });

  it('scales bars against the series maximum', () => {
    expect(scaleBars([0, 50, 100])).toEqual([0, 50, 100]);
    expect(scaleBars(['10', '20'])).toEqual([50, 100]);
    expect(scaleBars([0, 0, 0])).toEqual([0, 0, 0]);
    expect(scaleBars([])).toEqual([]);
  });

  it('clamps bar percent to 0–100', () => {
    expect(barPercent(200, 100)).toBe(100);
    expect(barPercent(-1, 100)).toBe(0);
    expect(barPercent(10, 0)).toBe(0);
  });

  it('computes share of total', () => {
    expect(percentOfTotal(1, 4)).toBe(25);
    expect(percentOfTotal('3', '4')).toBe(75);
    expect(percentOfTotal(5, 0)).toBe(0);
    expect(percentOfTotal(0, 10)).toBe(0);
  });

  it('sums string and number values', () => {
    expect(sumValues(['1.5', 2, null, 'x'])).toBe(3.5);
  });
});
