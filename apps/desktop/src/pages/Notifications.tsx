import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import { formatDateTime } from '../lib/format';
import { NOTIFICATION_TYPE_LABELS } from '../lib/realtime';
import { useAuth } from '../stores/auth';
import { Badge, Button, Card, EmptyState, ErrorState, PageTitle, Spinner } from '../components/ui';

export default function Notifications() {
  const qc = useQueryClient();
  const hasPermission = useAuth((s) => s.hasPermission);
  // Polling fallback (15 s) ; le WebSocket invalide en temps réel.
  const q = useQuery({ queryKey: ['notifications'], queryFn: api.notifications, refetchInterval: 15_000 });
  const prefsQ = useQuery({
    queryKey: ['notification-preferences'], queryFn: api.notificationPreferences,
  });
  const invalidate = () => qc.invalidateQueries({ queryKey: ['notifications'] });
  const readMut = useMutation({ mutationFn: (id: number) => api.markNotificationRead(id), onSuccess: invalidate });
  const readAllMut = useMutation({ mutationFn: api.markAllNotificationsRead, onSuccess: invalidate });
  const prefMut = useMutation({
    mutationFn: ({ type, enabled }: { type: string; enabled: boolean }) =>
      api.updateNotificationPreference(type, enabled),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['notification-preferences'] });
      invalidate();
    },
  });
  const scanMut = useMutation({ mutationFn: api.scanNotifications, onSuccess: invalidate });

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <PageTitle>Notifications{q.data ? ` (${q.data.unread_count} non lue(s))` : ''}</PageTitle>
        <div className="flex gap-2">
          {hasPermission('notifications.manage') && (
            <Button variant="secondary" disabled={scanMut.isPending}
              onClick={() => scanMut.mutate()}>
              Vérifier réservations & stock
            </Button>
          )}
          <Button variant="secondary" onClick={() => readAllMut.mutate()}>
            Tout marquer comme lu
          </Button>
        </div>
      </div>
      {scanMut.isSuccess && (
        <p className="mb-4 text-sm text-slate-500 dark:text-slate-400">
          Vérification terminée : {scanMut.data.reservation_reminders_created} rappel(s)
          de réservation, {scanMut.data.low_stock_created} alerte(s) de stock.
        </p>
      )}
      {[readMut, readAllMut, prefMut, scanMut].map(
        (m, i) => m.isError && <ErrorState key={i} error={m.error} />)}

      {prefsQ.data && (
        <Card className="mb-4">
          <h2 className="mb-2 font-semibold">Mes préférences</h2>
          <div className="flex flex-wrap gap-x-5 gap-y-2">
            {prefsQ.data.items.map((p) => (
              <label key={p.type} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={p.enabled}
                  disabled={prefMut.isPending}
                  onChange={(e) => prefMut.mutate(
                    { type: p.type, enabled: e.target.checked })} />
                {NOTIFICATION_TYPE_LABELS[p.type] ?? p.type}
              </label>
            ))}
          </div>
        </Card>
      )}

      {q.isPending && <Spinner />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && q.data.items.length === 0 && <EmptyState text="Aucune notification." />}
      <div className="space-y-2">
        {(q.data?.items ?? []).map((n) => (
          <Card key={n.id} className={n.is_read ? 'opacity-60' : ''}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-semibold">{n.title}</h3>
              <span className="flex gap-1">
                <Badge tone="stone">
                  {NOTIFICATION_TYPE_LABELS[n.type] ?? n.type}
                </Badge>
                {n.priority === 'HIGH' && <Badge tone="red">Urgent</Badge>}
                {!n.is_read && <Badge tone="amber">Nouveau</Badge>}
              </span>
            </div>
            <p className="mt-1 text-sm">{n.message}</p>
            <p className="mt-1 text-xs text-slate-500">{formatDateTime(n.created_at)}</p>
            <div className="mt-2 flex gap-2">
              {n.order_id && (
                <Link to="/commandes" className="rounded-xl bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-700">
                  Voir les commandes
                </Link>
              )}
              {n.entity_type === 'ingredient' && (
                <Link to="/stock" className="rounded-xl bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-700">
                  Voir le stock
                </Link>
              )}
              {n.entity_type === 'reservation' && (
                <Link to="/reservations" className="rounded-xl bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-700">
                  Voir les réservations
                </Link>
              )}
              {n.entity_type === 'backup' && hasPermission('backups.view') && (
                <Link to="/sauvegardes" className="rounded-xl bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-700">
                  Voir les sauvegardes
                </Link>
              )}
              {!n.is_read && (
                <Button variant="secondary" onClick={() => readMut.mutate(n.id)}>Marquer comme lu</Button>
              )}
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
