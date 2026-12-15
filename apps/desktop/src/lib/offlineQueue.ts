import type { CreateOrderPayload } from '../api/types';

/**
 * Offline POS queue (see docs/offline-sync-design.md).
 * Orders created while the server is unreachable are persisted in
 * localStorage with their idempotency key, then replayed sequentially.
 * Payments are never queued; discounted orders are blocked offline by the
 * POS screen before enqueueing.
 */

export const OFFLINE_QUEUE_KEY = 'rms_offline_queue';

export interface QueueStorage {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
  removeItem(key: string): void;
}

export type QueuedOrderPayload = CreateOrderPayload & { idempotency_key: string };

export interface QueuedOrder {
  id: string;
  payload: QueuedOrderPayload;
  status: 'pending' | 'conflict';
  error: string | null;
  created_at: string;
  attempts: number;
}

export interface SyncResult {
  synced: number;
  conflicts: number;
  remaining: number;
  /** True when sync stopped early (network or unexpected error). */
  stopped: boolean;
}

export function generateIdempotencyKey(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID();
  return `pos-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
}

function defaultStorage(): QueueStorage {
  if (typeof localStorage !== 'undefined') return localStorage;
  const mem = new Map<string, string>();
  return {
    getItem: (k) => mem.get(k) ?? null,
    setItem: (k, v) => { mem.set(k, v); },
    removeItem: (k) => { mem.delete(k); },
  };
}

function errorStatus(e: unknown): number | null {
  if (e && typeof e === 'object' && 'status' in e) {
    const s = (e as { status: unknown }).status;
    if (typeof s === 'number') return s;
  }
  return null;
}

function errorMessage(e: unknown): string {
  return e instanceof Error ? e.message : 'Erreur inconnue lors de la synchronisation.';
}

export function createOfflineQueue(storage: QueueStorage = defaultStorage()) {
  function list(): QueuedOrder[] {
    try {
      const raw = storage.getItem(OFFLINE_QUEUE_KEY);
      if (!raw) return [];
      const parsed = JSON.parse(raw) as unknown;
      if (!Array.isArray(parsed)) return [];
      return parsed.filter(
        (e): e is QueuedOrder =>
          !!e && typeof e === 'object'
          && typeof (e as QueuedOrder).id === 'string'
          && !!(e as QueuedOrder).payload
          && typeof (e as QueuedOrder).payload.idempotency_key === 'string',
      );
    } catch {
      return [];
    }
  }

  function save(entries: QueuedOrder[]): void {
    if (entries.length === 0) storage.removeItem(OFFLINE_QUEUE_KEY);
    else storage.setItem(OFFLINE_QUEUE_KEY, JSON.stringify(entries));
  }

  /** Adds an order; an already-queued idempotency key returns the existing entry. */
  function enqueue(payload: CreateOrderPayload): QueuedOrder {
    const entries = list();
    const key = payload.idempotency_key ?? generateIdempotencyKey();
    const existing = entries.find((e) => e.payload.idempotency_key === key);
    if (existing) return existing;
    const entry: QueuedOrder = {
      id: generateIdempotencyKey(),
      payload: { ...payload, idempotency_key: key },
      status: 'pending',
      error: null,
      created_at: new Date().toISOString(),
      attempts: 0,
    };
    save([...entries, entry]);
    return entry;
  }

  /** Abandon / drop an entry (also used after a successful sync). */
  function remove(id: string): void {
    save(list().filter((e) => e.id !== id));
  }

  function markConflict(id: string, error: string): void {
    save(list().map((e) => (e.id === id ? { ...e, status: 'conflict' as const, error } : e)));
  }

  function counts(): { pending: number; conflict: number; total: number } {
    const entries = list();
    return {
      pending: entries.filter((e) => e.status === 'pending').length,
      conflict: entries.filter((e) => e.status === 'conflict').length,
      total: entries.length,
    };
  }

  /**
   * Replays pending entries sequentially through `sender` (the real API call).
   * - success: entry removed (server deduplicates on idempotency_key);
   * - network error (status 0): stop, entries stay pending;
   * - 409/422: entry marked conflict, continue with the next one;
   * - any other error: stop, entry stays pending.
   * Conflict entries are skipped until manually abandoned.
   */
  async function syncQueue(
    sender: (entry: QueuedOrder) => Promise<unknown>,
  ): Promise<SyncResult> {
    let synced = 0;
    let conflicts = 0;
    let stopped = false;
    for (const entry of list().filter((e) => e.status === 'pending')) {
      try {
        await sender(entry);
        remove(entry.id);
        synced += 1;
      } catch (e) {
        const status = errorStatus(e);
        if (status === 409 || status === 422) {
          markConflict(entry.id, errorMessage(e));
          conflicts += 1;
          continue;
        }
        // Network (0) or unexpected: keep pending, stop to preserve order.
        save(list().map((x) => (x.id === entry.id ? { ...x, attempts: x.attempts + 1 } : x)));
        stopped = true;
        break;
      }
    }
    return { synced, conflicts, remaining: counts().pending, stopped };
  }

  return { list, enqueue, remove, markConflict, counts, syncQueue };
}

export const offlineQueue = createOfflineQueue();
