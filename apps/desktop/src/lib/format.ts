import type { OrderStatus, OrderType, PaymentMethod, TableStatus, ReservationStatus } from '../api/types';

const mad = new Intl.NumberFormat('fr-MA', { style: 'currency', currency: 'MAD' });

export function formatMAD(value: string | number | null | undefined): string {
  const n = typeof value === 'string' ? Number(value) : value;
  if (n === null || n === undefined || Number.isNaN(n)) return '—';
  return mad.format(n);
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat('fr-MA', { dateStyle: 'short', timeStyle: 'short' }).format(d);
}

export const STATUS_LABELS: Record<OrderStatus, string> = {
  DRAFT: 'Brouillon',
  CONFIRMED: 'Confirmée',
  SENT_TO_KITCHEN: 'Envoyée en cuisine',
  PREPARING: 'En préparation',
  READY: 'Prête',
  SERVED: 'Servie',
  COMPLETED: 'Terminée',
  CANCELLED: 'Annulée',
};

export const ALL_STATUSES = Object.keys(STATUS_LABELS) as OrderStatus[];

/** Transitions valides depuis chaque statut (le backend reste l'autorité). */
export const NEXT_STATUSES: Record<OrderStatus, OrderStatus[]> = {
  DRAFT: ['CONFIRMED', 'CANCELLED'],
  CONFIRMED: ['SENT_TO_KITCHEN', 'CANCELLED'],
  SENT_TO_KITCHEN: ['PREPARING', 'CANCELLED'],
  PREPARING: ['READY'],
  READY: ['SERVED'],
  SERVED: ['COMPLETED'],
  COMPLETED: [],
  CANCELLED: [],
};

export const TRANSITION_LABELS: Partial<Record<OrderStatus, string>> = {
  CONFIRMED: 'Confirmer',
  SENT_TO_KITCHEN: 'Envoyer en cuisine',
  PREPARING: 'Commencer',
  READY: 'Prêt',
  SERVED: 'Marquer servie',
  COMPLETED: 'Terminer',
  CANCELLED: 'Annuler',
};

export const ORDER_TYPE_LABELS: Record<OrderType, string> = {
  DINE_IN: 'Sur place',
  TAKEAWAY: 'À emporter',
  DELIVERY: 'Livraison',
};

export const PAYMENT_METHOD_LABELS: Record<PaymentMethod, string> = {
  CASH: 'Espèces',
  CARD: 'Carte',
  MIXED: 'Mixte',
};

export const PAYMENT_STATUS_LABELS: Record<string, string> = {
  UNPAID: 'Non payée',
  PARTIAL: 'Partiellement payée',
  PARTIALLY_PAID: 'Partiellement payée',
  PAID: 'Payée',
  REFUNDED: 'Remboursée',
};

export function paymentStatusLabel(status: string): string {
  return PAYMENT_STATUS_LABELS[status] ?? status;
}

export const TABLE_STATUS_LABELS: Record<TableStatus, string> = {
  FREE: 'Libre', OCCUPIED: 'Occupée', RESERVED: 'Réservée',
  BILL_REQUESTED: 'Addition demandée', OUT_OF_SERVICE: 'Hors service',
};
export const RESERVATION_STATUS_LABELS: Record<ReservationStatus, string> = {
  PENDING: 'En attente', CONFIRMED: 'Confirmée', SEATED: 'Installée',
  CANCELLED: 'Annulée', NO_SHOW: 'Absent (no-show)',
};

export const CASH_SESSION_STATUS_LABELS: Record<string, string> = {
  OPEN: 'Ouverte', CLOSED: 'Fermée',
};
export const CASH_MOVEMENT_LABELS: Record<string, string> = {
  IN: 'Entrée de caisse', OUT: 'Sortie de caisse',
  EXPENSE: 'Dépense', WITHDRAWAL: 'Retrait',
};
export const DELIVERY_STATUS_LABELS: Record<string, string> = {
  PENDING: 'En attente', ASSIGNED: 'Assignée', PICKED_UP: 'Récupérée',
  ON_THE_WAY: 'En route', DELIVERED: 'Livrée', CANCELLED: 'Annulée', FAILED: 'Échec',
};
/** Transitions de livraison valides (le backend reste l'autorité). */
export const DELIVERY_NEXT_STATUSES: Record<string, string[]> = {
  PENDING: ['CANCELLED', 'FAILED'],
  ASSIGNED: ['PICKED_UP', 'CANCELLED', 'FAILED'],
  PICKED_UP: ['ON_THE_WAY', 'FAILED'],
  ON_THE_WAY: ['DELIVERED', 'FAILED'],
  DELIVERED: [], CANCELLED: [], FAILED: [],
};
export const DELIVERY_TRANSITION_LABELS: Record<string, string> = {
  PICKED_UP: 'Récupérée par le livreur', ON_THE_WAY: 'En route',
  DELIVERED: 'Marquer livrée', CANCELLED: 'Annuler', FAILED: 'Marquer échec',
};
export const SHIFT_STATUS_LABELS: Record<string, string> = {
  SCHEDULED: 'Planifié', COMPLETED: 'Terminé', CANCELLED: 'Annulé',
};
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat('fr-MA', { dateStyle: 'short' }).format(d);
}
