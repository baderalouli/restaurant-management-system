import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type { Order, OrderStatus } from '../api/types';
import { formatDateTime, ORDER_TYPE_LABELS, STATUS_LABELS } from '../lib/format';
import { Badge, Button, Card, EmptyState, ErrorState, PageTitle, Spinner } from '../components/ui';

const COLUMNS: { status: OrderStatus; action?: { to: OrderStatus; label: string } }[] = [
  { status: 'SENT_TO_KITCHEN', action: { to: 'PREPARING', label: 'Commencer' } },
  { status: 'PREPARING', action: { to: 'READY', label: 'Prêt' } },
  { status: 'READY' },
];

function KitchenColumn({ status, action }: (typeof COLUMNS)[number]) {
  const queryClient = useQueryClient();
  const q = useQuery({
    queryKey: ['orders', status],
    queryFn: () => api.orders(status),
    refetchInterval: 5000,
  });
  const mut = useMutation({
    mutationFn: (order: Order) => api.transition(order.id, action!.to),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['orders'] }),
  });

  return (
    <div>
      <h2 className="mb-3 font-semibold">
        {STATUS_LABELS[status]} {q.data && <Badge tone="amber">{q.data.length}</Badge>}
      </h2>
      {q.isPending && <Spinner />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {mut.isError && <ErrorState error={mut.error} />}
      {q.data && q.data.length === 0 && <EmptyState text="Aucune commande." />}
      <div className="space-y-3">
        {(q.data ?? []).map((o) => (
          <Card key={o.id}>
            <p className="flex items-center justify-between">
              <strong>{o.order_number}</strong>
              <span className="text-xs text-slate-500 dark:text-slate-400">{formatDateTime(o.created_at)}</span>
            </p>
            <p className="text-sm text-slate-500 dark:text-slate-400">
              {ORDER_TYPE_LABELS[o.order_type]}
              {o.table_number ? ` · Table ${o.table_number}` : ''}
              {o.customer_name ? ` · ${o.customer_name}` : ''}
            </p>
            <ul className="mt-2 space-y-1 text-sm">
              {o.items.map((it, i) => (
                <li key={i}>
                  <strong>{it.quantity} ×</strong> {it.product_name}
                  {it.note ? <span className="block text-xs text-amber-700 dark:text-amber-400">Note : {it.note}</span> : null}
                </li>
              ))}
            </ul>
            {action && (
              <Button className="mt-3 w-full" disabled={mut.isPending} onClick={() => mut.mutate(o)}>
                {action.label}
              </Button>
            )}
          </Card>
        ))}
      </div>
    </div>
  );
}

export default function Kitchen() {
  return (
    <div>
      <PageTitle>Cuisine</PageTitle>
      <p className="mb-4 text-sm text-slate-500 dark:text-slate-400">Mise à jour en temps réel (WebSocket), avec actualisation automatique toutes les 5 secondes en secours.</p>
      <div className="grid gap-4 md:grid-cols-3">
        {COLUMNS.map((col) => (
          <KitchenColumn key={col.status} {...col} />
        ))}
      </div>
    </div>
  );
}
