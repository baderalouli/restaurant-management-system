import { describe, expect, it } from 'vitest';
import {
  addToCart, cartEstimate, newIdempotencyKey, setNote, setQuantity, toOrderItems,
} from '../qrCart';

const harira = { id: 1, name: 'Harira', price: '25.00' };
const tajine = { id: 2, name: 'Tajine', price: '75.00' };

describe('qrCart', () => {
  it('adds products and increments existing lines', () => {
    let lines = addToCart([], harira);
    lines = addToCart(lines, harira);
    lines = addToCart(lines, tajine);
    expect(lines).toHaveLength(2);
    expect(lines[0].quantity).toBe(2);
    expect(cartEstimate(lines)).toBe(125);
  });

  it('caps quantity at 50 and removes lines at zero', () => {
    let lines = addToCart([], harira);
    lines = setQuantity(lines, 1, 999);
    expect(lines[0].quantity).toBe(50);
    lines = setQuantity(lines, 1, 0);
    expect(lines).toHaveLength(0);
  });

  it('keeps per-item notes, truncated to 300 chars, in the payload', () => {
    let lines = addToCart([], harira);
    lines = setNote(lines, 1, 'Sans coriandre');
    expect(toOrderItems(lines)).toEqual([
      { product_id: 1, quantity: 1, note: 'Sans coriandre' },
    ]);
    lines = setNote(lines, 1, 'x'.repeat(400));
    expect(lines[0].note).toHaveLength(300);
    lines = setNote(lines, 1, '   ');
    expect(toOrderItems(lines)[0]).not.toHaveProperty('note');
  });

  it('never sends prices to the server', () => {
    const lines = addToCart([], tajine);
    const items = toOrderItems(lines);
    expect(items[0]).not.toHaveProperty('price');
    expect(Object.keys(items[0]).sort()).toEqual(['product_id', 'quantity']);
  });

  it('generates distinct idempotency keys', () => {
    const keys = new Set(Array.from({ length: 50 }, () => newIdempotencyKey()));
    expect(keys.size).toBe(50);
    for (const k of keys) expect(k.length).toBeGreaterThanOrEqual(8);
  });
});
