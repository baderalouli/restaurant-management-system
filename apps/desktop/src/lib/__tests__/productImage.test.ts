import { describe, expect, it } from 'vitest';
import { categoryFallback, productImageUrl } from '../productImage';

describe('productImageUrl', () => {
  it('resolves local seed paths under the app base', () => {
    expect(productImageUrl('/products/tajine-poulet.svg', 'Plats'))
      .toMatch(/products\/tajine-poulet\.svg$/);
  });
  it('falls back to category illustration when missing', () => {
    expect(productImageUrl(null, 'Plats')).toMatch(/default-plats\.svg$/);
    expect(categoryFallback('Boissons')).toMatch(/default-boissons\.svg$/);
  });
  it('keeps external URLs untouched', () => {
    expect(productImageUrl('https://example.com/a.jpg')).toBe('https://example.com/a.jpg');
  });
});
