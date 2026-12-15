import { describe, expect, it } from 'vitest';
import {
  createOfflineQueue, OFFLINE_QUEUE_KEY, type QueueStorage,
} from '../offlineQueue';
import type { CreateOrderPayload } from '../../api/types';

function memoryStorage(): QueueStorage & { data: Map<string, string> } {
  const data = new Map<string, string>();
  return {
    data,
    getItem: (k) => data.get(k) ?? null,
    setItem: (k, v) => { data.set(k, v); },
    removeItem: (k) => { data.delete(k); },
  };
}

const payload = (extra: Partial<CreateOrderPayload> = {}): CreateOrderPayload => ({
  order_type: 'TAKEAWAY',
  items: [{ product_id: 1, quantity: 2 }],
  ...extra,
});

class FakeApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

describe('offlineQueue', () => {
  it('enqueues with a generated idempotency key and persists', () => {
    const storage = memoryStorage();
    const q = createOfflineQueue(storage);
    const entry = q.enqueue(payload());
    expect(entry.payload.idempotency_key.length).toBeGreaterThanOrEqual(8);
    expect(entry.status).toBe('pending');
    // A fresh instance over the same storage sees the persisted entry.
    const reopened = createOfflineQueue(storage);
    expect(reopened.list()).toHaveLength(1);
    expect(reopened.list()[0].payload.idempotency_key).toBe(entry.payload.idempotency_key);
    expect(storage.data.has(OFFLINE_QUEUE_KEY)).toBe(true);
  });

  it('preserves a provided idempotency key and deduplicates on it', () => {
    const q = createOfflineQueue(memoryStorage());
    const a = q.enqueue(payload({ idempotency_key: 'key-123' }));
    const b = q.enqueue(payload({ idempotency_key: 'key-123' }));
    expect(a.payload.idempotency_key).toBe('key-123');
    expect(b.id).toBe(a.id);
    expect(q.list()).toHaveLength(1);
  });

  it('syncs successfully in order and empties the queue', async () => {
    const storage = memoryStorage();
    const q = createOfflineQueue(storage);
    q.enqueue(payload({ idempotency_key: 'k1' }));
    q.enqueue(payload({ idempotency_key: 'k2' }));
    const sent: string[] = [];
    const res = await q.syncQueue(async (e) => { sent.push(e.payload.idempotency_key); });
    expect(sent).toEqual(['k1', 'k2']);
    expect(res).toEqual({ synced: 2, conflicts: 0, remaining: 0, stopped: false });
    expect(q.list()).toHaveLength(0);
    expect(storage.data.has(OFFLINE_QUEUE_KEY)).toBe(false);
  });

  it('stops on network error (status 0) and keeps entries pending', async () => {
    const q = createOfflineQueue(memoryStorage());
    q.enqueue(payload({ idempotency_key: 'k1' }));
    q.enqueue(payload({ idempotency_key: 'k2' }));
    let calls = 0;
    const res = await q.syncQueue(async () => {
      calls += 1;
      throw new FakeApiError(0, 'Serveur injoignable');
    });
    expect(calls).toBe(1); // sequential: second entry not attempted
    expect(res.stopped).toBe(true);
    expect(res.synced).toBe(0);
    expect(q.counts()).toEqual({ pending: 2, conflict: 0, total: 2 });
    expect(q.list()[0].attempts).toBe(1);
  });

  it('marks 409/422 as conflict and continues with the next entry', async () => {
    const q = createOfflineQueue(memoryStorage());
    q.enqueue(payload({ idempotency_key: 'k1' }));
    q.enqueue(payload({ idempotency_key: 'k2' }));
    q.enqueue(payload({ idempotency_key: 'k3' }));
    const res = await q.syncQueue(async (e) => {
      if (e.payload.idempotency_key === 'k1') throw new FakeApiError(409, 'Table déjà occupée');
      if (e.payload.idempotency_key === 'k2') throw new FakeApiError(422, 'Produit indisponible');
    });
    expect(res).toEqual({ synced: 1, conflicts: 2, remaining: 0, stopped: false });
    const entries = q.list();
    expect(entries).toHaveLength(2);
    expect(entries.every((e) => e.status === 'conflict')).toBe(true);
    expect(entries[0].error).toContain('Table déjà occupée');
    // Conflicts are skipped by later syncs.
    const again = await q.syncQueue(async () => { throw new Error('ne doit pas être appelé'); });
    expect(again.synced).toBe(0);
  });

  it('stops on unexpected errors (e.g. 500) keeping the entry pending', async () => {
    const q = createOfflineQueue(memoryStorage());
    q.enqueue(payload({ idempotency_key: 'k1' }));
    q.enqueue(payload({ idempotency_key: 'k2' }));
    const res = await q.syncQueue(async () => { throw new FakeApiError(500, 'Erreur serveur'); });
    expect(res.stopped).toBe(true);
    expect(q.counts().pending).toBe(2);
  });

  it('abandon removes an entry; markConflict records the error', () => {
    const q = createOfflineQueue(memoryStorage());
    const a = q.enqueue(payload({ idempotency_key: 'k1' }));
    const b = q.enqueue(payload({ idempotency_key: 'k2' }));
    q.markConflict(a.id, 'Conflit de table');
    expect(q.list().find((e) => e.id === a.id)?.error).toBe('Conflit de table');
    q.remove(a.id);
    expect(q.list().map((e) => e.id)).toEqual([b.id]);
  });

  it('tolerates corrupted storage', () => {
    const storage = memoryStorage();
    storage.setItem(OFFLINE_QUEUE_KEY, '{pas du json');
    const q = createOfflineQueue(storage);
    expect(q.list()).toEqual([]);
    q.enqueue(payload());
    expect(q.list()).toHaveLength(1);
  });
});
