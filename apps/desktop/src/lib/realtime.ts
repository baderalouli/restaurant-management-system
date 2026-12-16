/** Logique pure du temps réel (testée par Vitest) : mapping événement →
 * clés React Query à invalider, backoff de reconnexion, URL WebSocket. */

export interface RealtimeEvent {
  id?: number;
  type: string;
  entity_type?: string | null;
  entity_id?: number | null;
  payload?: Record<string, unknown>;
}

const EVENT_QUERY_KEYS: Record<string, string[][]> = {
  'order.created': [['orders'], ['dashboard'], ['tables'], ['tasks']],
  'order.updated': [['orders'], ['dashboard'], ['tasks']],
  'order.status_changed': [['orders'], ['dashboard'], ['tables'], ['tasks']],
  'order.payment': [['orders'], ['dashboard'], ['cash'], ['tasks']],
  'notification.created': [['notifications']],
  'table.changed': [['tables'], ['orders'], ['tasks']],
  'reservation.changed': [['reservations'], ['tables'], ['tasks']],
  'task.changed': [['tasks']],
  'tasks.changed': [['tasks']],
  'inventory.changed': [['ingredients'], ['stock-alerts'], ['dashboard']],
  'backup.created': [['backups'], ['notifications']],
  'backup.restored': [['backups'], ['notifications']],
};

export function queryKeysForEvent(type: string): string[][] {
  return EVENT_QUERY_KEYS[type] ?? [];
}

/** Backoff exponentiel plafonné : 1s, 2s, 4s … 30s max. */
export function nextBackoffMs(attempt: number): number {
  return Math.min(1000 * 2 ** Math.max(attempt, 0), 30_000);
}

export function websocketUrl(apiUrl: string, origin?: string): string {
  if (apiUrl) return `${apiUrl.replace(/^http/, 'ws')}/ws/events`;
  const base = origin ?? (typeof window !== 'undefined' ? window.location.origin : 'http://127.0.0.1:5173');
  return `${base.replace(/^http/, 'ws')}/ws/events`;
}

export const NOTIFICATION_TYPE_LABELS: Record<string, string> = {
  QR_ORDER: 'Commandes QR',
  ORDER_READY: 'Commandes prêtes (cuisine)',
  LOW_STOCK: 'Stock faible',
  RESERVATION_REMINDER: 'Rappels de réservation',
  BACKUP_SUCCESS: 'Sauvegardes réussies',
  BACKUP_FAILURE: 'Échecs de sauvegarde',
  BACKUP_RESTORED: 'Restaurations',
};
