/** Pure cart logic for the public QR menu (unit-tested with Vitest). */
export interface CartLine {
  productId: number;
  name: string;
  price: number;
  quantity: number;
  note: string;
}

export const MAX_QTY_PER_ITEM = 50;

export function addToCart(lines: CartLine[], product: { id: number; name: string; price: string }): CartLine[] {
  const existing = lines.find((l) => l.productId === product.id);
  if (existing) {
    return lines.map((l) =>
      l.productId === product.id
        ? { ...l, quantity: Math.min(l.quantity + 1, MAX_QTY_PER_ITEM) }
        : l,
    );
  }
  return [...lines, { productId: product.id, name: product.name, price: Number(product.price), quantity: 1, note: '' }];
}

export function setQuantity(lines: CartLine[], productId: number, quantity: number): CartLine[] {
  if (quantity <= 0) return lines.filter((l) => l.productId !== productId);
  return lines.map((l) =>
    l.productId === productId ? { ...l, quantity: Math.min(quantity, MAX_QTY_PER_ITEM) } : l,
  );
}

export function setNote(lines: CartLine[], productId: number, note: string): CartLine[] {
  return lines.map((l) => (l.productId === productId ? { ...l, note: note.slice(0, 300) } : l));
}

/** Local estimate only — the server recomputes official totals. */
export function cartEstimate(lines: CartLine[]): number {
  return lines.reduce((sum, l) => sum + l.price * l.quantity, 0);
}

export function toOrderItems(lines: CartLine[]) {
  return lines.map((l) => ({
    product_id: l.productId,
    quantity: l.quantity,
    ...(l.note.trim() ? { note: l.note.trim() } : {}),
  }));
}

export function newIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID();
  return `qr-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
}
