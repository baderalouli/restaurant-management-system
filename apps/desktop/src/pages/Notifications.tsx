import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import { formatDateTime } from '../lib/format';
import { Badge, Button, Card, EmptyState, ErrorState, PageTitle, Spinner } from '../components/ui';

export default function Notifications() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ['notifications'], queryFn: api.notifications, refetchInterval: 15_000 });
  const invalidate = () => qc.invalidateQueries({ queryKey: ['notifications'] });
  const readMut = useMutation({ mutationFn: (id: number) => api.markNotificationRead(id), onSuccess: invalidate });
  const readAllMut = useMutation({ mutationFn: api.markAllNotificationsRead, onSuccess: invalidate });

  return (
    <div>
      <div className="mb-4 flex items-center justify-between">
        <PageTitle>Notifications{q.data ? ` (${q.data.unread_count} non lue(s))` : ''}</PageTitle>
        <Button variant="secondary" onClick={() => readAllMut.mutate()}>Tout marquer comme lu</Button>
      </div>
      {q.isPending && <Spinner />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && q.data.items.length === 0 && <EmptyState text="Aucune notification." />}
      <div className="space-y-2">
        {(q.data?.items ?? []).map((n) => (
          <Card key={n.id} className={n.is_read ? 'opacity-60' : ''}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-semibold">{n.title}</h3>
              {!n.is_read && <Badge tone="amber">Nouveau</Badge>}
            </div>
            <p className="mt-1 text-sm">{n.message}</p>
            <p className="mt-1 text-xs text-stone-500">{formatDateTime(n.created_at)}</p>
            <div className="mt-2 flex gap-2">
              {n.order_id && (
                <Link to="/commandes" className="rounded-lg bg-amber-600 px-3 py-2 text-sm font-medium text-white hover:bg-amber-700">
                  Voir les commandes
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
