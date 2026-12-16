import { useMemo, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type {
  Order, ReservationStatus, TableStatus, TaskReservation, TaskTable, WaiterTasks,
} from '../api/types';
import {
  formatDateTime, formatMAD, ORDER_TYPE_LABELS, RESERVATION_STATUS_LABELS,
  STATUS_LABELS, TABLE_STATUS_LABELS,
} from '../lib/format';
import { useAuth } from '../stores/auth';
import {
  Badge, Button, Card, EmptyState, ErrorState, Label, PageTitle, Select, Spinner,
  type BadgeTone,
} from '../components/ui';
import { Icon } from '../components/icons';

interface TaskAction {
  key: string;
  success: string;
  run: () => Promise<unknown>;
}

interface WaiterOption {
  id: number;
  label: string;
}

const STATUS_TONES: Record<string, BadgeTone> = {
  DRAFT: 'amber', CONFIRMED: 'blue', SENT_TO_KITCHEN: 'indigo',
  PREPARING: 'indigo', READY: 'green', SERVED: 'slate',
  COMPLETED: 'slate', CANCELLED: 'red',
};

const TABLE_TONES: Record<string, BadgeTone> = {
  FREE: 'green', OCCUPIED: 'amber', RESERVED: 'blue',
  BILL_REQUESTED: 'red', OUT_OF_SERVICE: 'slate',
};

function Section({
  title, count, emptyText, children,
}: {
  title: string;
  count: number;
  emptyText: string;
  children: ReactNode;
}) {
  return (
    <section className="mt-6">
      <h2 className="mb-3 flex items-center gap-2 font-semibold text-slate-900 dark:text-white">
        {title}
        <Badge tone={count > 0 ? 'indigo' : 'slate'}>{count}</Badge>
      </h2>
      {count === 0 ? (
        <Card><EmptyState text={emptyText} /></Card>
      ) : children}
    </section>
  );
}

function OrderCard({
  order, actionLabel, actionPending, onAction,
  waiterOptions, currentWaiterId, onReassign, reassignPending,
}: {
  order: Order;
  actionLabel?: string;
  actionPending?: boolean;
  onAction?: () => void;
  waiterOptions?: WaiterOption[];
  currentWaiterId?: number | null;
  onReassign?: (waiterId: number) => void;
  reassignPending?: boolean;
}) {
  const isQr = (order.source ?? '').toUpperCase().includes('QR');
  return (
    <Card className="transition hover:-translate-y-0.5 hover:shadow-lift">
      <p className="flex flex-wrap items-center justify-between gap-2">
        <strong className="text-slate-900 dark:text-white">{order.order_number}</strong>
        <span className="text-xs text-slate-500 dark:text-slate-400">
          {order.created_at ? formatDateTime(order.created_at) : ''}
        </span>
      </p>
      <p className="mt-2 flex flex-wrap gap-1.5">
        <Badge tone={STATUS_TONES[order.status] ?? 'slate'}>
          {STATUS_LABELS[order.status] ?? order.status}
        </Badge>
        {isQr && <Badge tone="amber">QR</Badge>}
        {order.order_type && (
          <Badge tone="slate">{ORDER_TYPE_LABELS[order.order_type] ?? order.order_type}</Badge>
        )}
      </p>
      <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
        {order.table_number ? `Table ${order.table_number}` : 'Sans table'}
        {order.customer_name ? ` · ${order.customer_name}` : ''}
      </p>
      {(order.items ?? []).length > 0 && (
        <ul className="mt-2 space-y-1 text-sm">
          {(order.items ?? []).map((it, i) => (
            <li key={it.id ?? i}>
              <strong>{it.quantity} ×</strong> {it.product_name}
              {it.note ? (
                <span className="block text-xs text-amber-700 dark:text-amber-400">Note : {it.note}</span>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      <p className="mt-3 flex items-center justify-between border-t border-slate-200 pt-2 text-sm dark:border-slate-800">
        <span className="text-slate-500 dark:text-slate-400">Total</span>
        <strong>{formatMAD(order.total)}</strong>
      </p>
      {actionLabel && onAction && (
        <Button className="mt-3 w-full" disabled={actionPending} onClick={onAction}>
          {actionPending ? 'En cours…' : actionLabel}
        </Button>
      )}
      {waiterOptions && onReassign && (
        <div className="mt-3">
          <Label>Réassigner à un serveur</Label>
          <Select
            className="w-full"
            aria-label={`Réassigner la commande ${order.order_number}`}
            value={currentWaiterId ?? ''}
            disabled={reassignPending}
            onChange={(e) => {
              if (e.target.value) onReassign(Number(e.target.value));
            }}
          >
            <option value="">— Choisir un serveur —</option>
            {waiterOptions.map((w) => (
              <option key={w.id} value={w.id}>{w.label}</option>
            ))}
          </Select>
        </div>
      )}
    </Card>
  );
}

function TableCard({
  table, waiterOptions, currentWaiterId, onReassign, reassignPending,
}: {
  table: TaskTable;
  waiterOptions?: WaiterOption[];
  currentWaiterId?: number | null;
  onReassign?: (waiterId: number | null) => void;
  reassignPending?: boolean;
}) {
  return (
    <Card className="transition hover:-translate-y-0.5 hover:shadow-lift">
      <p className="flex flex-wrap items-center justify-between gap-2">
        <strong className="text-slate-900 dark:text-white">{table.name}</strong>
        {table.status && (
          <Badge tone={TABLE_TONES[table.status] ?? 'slate'}>
            {TABLE_STATUS_LABELS[table.status as TableStatus] ?? table.status}
          </Badge>
        )}
      </p>
      <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
        {table.area_name ? `${table.area_name} · ` : ''}
        {table.capacity ? `${table.capacity} places` : 'Capacité non précisée'}
      </p>
      {table.active_order_number ? (
        <p className="mt-2 text-sm">
          Commande en cours :{' '}
          <Link to="/commandes" className="font-medium text-indigo-600 hover:underline dark:text-indigo-400">
            {table.active_order_number}
          </Link>
        </p>
      ) : (
        <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">Aucune commande en cours.</p>
      )}
      {waiterOptions && onReassign && (
        <div className="mt-3">
          <Label>Serveur assigné</Label>
          <Select
            className="w-full"
            aria-label={`Assigner la table ${table.name}`}
            value={currentWaiterId ?? ''}
            disabled={reassignPending}
            onChange={(e) => onReassign(e.target.value ? Number(e.target.value) : null)}
          >
            <option value="">Non assignée</option>
            {waiterOptions.map((w) => (
              <option key={w.id} value={w.id}>{w.label}</option>
            ))}
          </Select>
        </div>
      )}
    </Card>
  );
}

function ReservationCard({
  reservation, actionPending, onSeat,
}: {
  reservation: TaskReservation;
  actionPending?: boolean;
  onSeat: () => void;
}) {
  return (
    <Card className="transition hover:-translate-y-0.5 hover:shadow-lift">
      <p className="flex flex-wrap items-center justify-between gap-2">
        <strong className="text-slate-900 dark:text-white">
          {reservation.customer_name ?? 'Client'}
        </strong>
        {reservation.status && (
          <Badge tone="blue">
            {RESERVATION_STATUS_LABELS[reservation.status as ReservationStatus] ?? reservation.status}
          </Badge>
        )}
      </p>
      <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">
        {reservation.starts_at ? formatDateTime(reservation.starts_at) : 'Heure non précisée'}
        {reservation.party_size ? ` · ${reservation.party_size} personne(s)` : ''}
        {reservation.table_name ? ` · Table ${reservation.table_name}` : ''}
      </p>
      {reservation.notes && <p className="mt-1 text-sm">{reservation.notes}</p>}
      <Button className="mt-3 w-full" disabled={actionPending} onClick={onSeat}>
        {actionPending ? 'En cours…' : 'Installer'}
      </Button>
    </Card>
  );
}

const GRID = 'grid gap-3 sm:grid-cols-2 xl:grid-cols-3';

export default function MesTaches() {
  const queryClient = useQueryClient();
  const hasPermission = useAuth((s) => s.hasPermission);
  const canManage = hasPermission('tasks.manage');
  const [view, setView] = useState<'mine' | 'manager'>('mine');
  const [info, setInfo] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // Actualisation automatique toutes les 10 s ; le temps réel (WebSocket)
  // invalide aussi la clé ['tasks'] dès qu'une commande/table/réservation change.
  const meQ = useQuery({
    queryKey: ['tasks', 'me'], queryFn: api.tasksMe, refetchInterval: 10_000,
  });
  const overviewQ = useQuery({
    queryKey: ['tasks', 'overview'], queryFn: api.tasksOverview,
    refetchInterval: 10_000, enabled: canManage && view === 'manager',
  });
  const staffQ = useQuery({
    queryKey: ['staff'], queryFn: api.staff,
    enabled: canManage && view === 'manager', retry: false,
  });

  const waiterOptions = useMemo<WaiterOption[]>(() => {
    const staffWaiters = (staffQ.data ?? []).filter((s) =>
      (s.roles ?? []).some((r) => {
        const role = r.toUpperCase();
        return role.includes('WAITER') || role.includes('SERVEUR');
      }));
    if (staffWaiters.length > 0) {
      return staffWaiters.map((s) => ({ id: s.id, label: s.full_name || s.username || `#${s.id}` }));
    }
    // Repli : les serveurs renvoyés par la vue manager.
    return (overviewQ.data?.waiters ?? []).map((w) => ({
      id: w.waiter.id,
      label: w.waiter.full_name || w.waiter.username || `#${w.waiter.id}`,
    }));
  }, [staffQ.data, overviewQ.data]);

  const actionMut = useMutation({
    mutationFn: (action: TaskAction) => action.run(),
    onSuccess: (_data, action) => {
      setInfo(action.success);
      setActionError(null);
      queryClient.invalidateQueries({ queryKey: ['tasks'] });
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      queryClient.invalidateQueries({ queryKey: ['tables'] });
      queryClient.invalidateQueries({ queryKey: ['reservations'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard'] });
    },
    onError: (e) => {
      setInfo(null);
      setActionError(e instanceof Error ? e.message : 'Action impossible.');
    },
  });

  const run = (action: TaskAction) => actionMut.mutate(action);
  const isPending = (key: string) =>
    actionMut.isPending && actionMut.variables?.key === key;

  const confirmQr = (o: Order) => run({
    key: `confirm-qr-${o.id}`,
    success: `Commande ${o.order_number} confirmée et envoyée en cuisine.`,
    run: () => api.confirmQrOrder(o.id),
  });
  const serve = (o: Order) => run({
    key: `serve-${o.id}`,
    success: `Commande ${o.order_number} marquée comme servie.`,
    run: () => api.serveTaskOrder(o.id),
  });
  const claim = (o: Order) => run({
    key: `claim-${o.id}`,
    success: `Commande ${o.order_number} prise en charge.`,
    run: () => api.claimTaskOrder(o.id),
  });
  const seat = (r: TaskReservation) => run({
    key: `seat-${r.id}`,
    success: `Réservation de ${r.customer_name ?? 'client'} installée.`,
    run: () => api.seatTaskReservation(r.id),
  });
  const reassignOrder = (o: Order, waiterId: number) => run({
    key: `assign-order-${o.id}`,
    success: `Commande ${o.order_number} réassignée.`,
    run: () => api.assignTaskOrder(o.id, waiterId),
  });
  const reassignTable = (t: TaskTable, waiterId: number | null) => run({
    key: `assign-table-${t.id}`,
    success: waiterId === null ? `Table ${t.name} désassignée.` : `Table ${t.name} réassignée.`,
    run: () => api.assignTaskTable(t.id, waiterId),
  });

  const data = meQ.data;
  const counts = data?.counts;
  const countCards = data ? [
    { label: 'Mes tables', value: counts?.tables ?? data.tables?.length ?? 0 },
    { label: 'QR à confirmer', value: counts?.qr_to_confirm ?? data.qr_to_confirm?.length ?? 0 },
    { label: 'Prêts à servir', value: counts?.ready_to_serve ?? data.ready_to_serve?.length ?? 0 },
    { label: 'Commandes actives', value: counts?.active_orders ?? data.active_orders?.length ?? 0 },
    { label: 'Réservations', value: counts?.reservations ?? data.reservations_to_seat?.length ?? 0 },
  ] : [];

  const renderWaiterSections = (tasks: WaiterTasks, manager: boolean) => {
    const waiterId = tasks.waiter?.id;
    return (
      <>
        <Section
          title="Commandes QR à confirmer"
          count={tasks.qr_to_confirm?.length ?? 0}
          emptyText="Aucune commande QR en attente de confirmation."
        >
          <div className={GRID}>
            {(tasks.qr_to_confirm ?? []).map((o) => (
              <OrderCard
                key={o.id} order={o}
                actionLabel="Confirmer et envoyer en cuisine"
                actionPending={isPending(`confirm-qr-${o.id}`)}
                onAction={() => confirmQr(o)}
                {...(manager ? {
                  waiterOptions,
                  currentWaiterId: o.waiter_id ?? waiterId,
                  onReassign: (wid: number) => reassignOrder(o, wid),
                  reassignPending: isPending(`assign-order-${o.id}`),
                } : {})}
              />
            ))}
          </div>
        </Section>

        <Section
          title="Prêts à servir"
          count={tasks.ready_to_serve?.length ?? 0}
          emptyText="Aucun plat prêt à servir pour le moment."
        >
          <div className={GRID}>
            {(tasks.ready_to_serve ?? []).map((o) => (
              <OrderCard
                key={o.id} order={o}
                actionLabel="Marquer servi"
                actionPending={isPending(`serve-${o.id}`)}
                onAction={() => serve(o)}
                {...(manager ? {
                  waiterOptions,
                  currentWaiterId: o.waiter_id ?? waiterId,
                  onReassign: (wid: number) => reassignOrder(o, wid),
                  reassignPending: isPending(`assign-order-${o.id}`),
                } : {})}
              />
            ))}
          </div>
        </Section>

        <Section
          title={manager ? 'Tables assignées' : 'Mes tables'}
          count={tasks.tables?.length ?? 0}
          emptyText={manager
            ? 'Aucune table assignée à ce serveur.'
            : 'Aucune table ne vous est assignée pour le moment.'}
        >
          <div className={GRID}>
            {(tasks.tables ?? []).map((t) => (
              <TableCard
                key={t.id} table={t}
                {...(manager ? {
                  waiterOptions,
                  currentWaiterId: t.waiter_id ?? waiterId,
                  onReassign: (wid: number | null) => reassignTable(t, wid),
                  reassignPending: isPending(`assign-table-${t.id}`),
                } : {})}
              />
            ))}
          </div>
        </Section>

        <Section
          title={manager ? 'Commandes actives' : 'Mes commandes actives'}
          count={tasks.active_orders?.length ?? 0}
          emptyText="Aucune commande active."
        >
          <div className={GRID}>
            {(tasks.active_orders ?? []).map((o) => (
              <OrderCard
                key={o.id} order={o}
                {...(manager ? {
                  waiterOptions,
                  currentWaiterId: o.waiter_id ?? waiterId,
                  onReassign: (wid: number) => reassignOrder(o, wid),
                  reassignPending: isPending(`assign-order-${o.id}`),
                } : {})}
              />
            ))}
          </div>
        </Section>

        <Section
          title="Réservations à installer"
          count={tasks.reservations_to_seat?.length ?? 0}
          emptyText="Aucune réservation à installer."
        >
          <div className={GRID}>
            {(tasks.reservations_to_seat ?? []).map((r) => (
              <ReservationCard
                key={r.id} reservation={r}
                actionPending={isPending(`seat-${r.id}`)}
                onSeat={() => seat(r)}
              />
            ))}
          </div>
        </Section>
      </>
    );
  };

  const renderUnassignedPool = (pool: Order[], manager: boolean) => (
    <Section
      title="Commandes non assignées"
      count={pool.length}
      emptyText="Aucune commande non assignée : tout est pris en charge."
    >
      <div className={GRID}>
        {pool.map((o) => (
          <OrderCard
            key={o.id} order={o}
            actionLabel="Prendre en charge"
            actionPending={isPending(`claim-${o.id}`)}
            onAction={() => claim(o)}
            {...(manager ? {
              waiterOptions,
              currentWaiterId: o.waiter_id ?? null,
              onReassign: (wid: number) => reassignOrder(o, wid),
              reassignPending: isPending(`assign-order-${o.id}`),
            } : {})}
          />
        ))}
      </div>
    </Section>
  );

  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <PageTitle>Mes tâches</PageTitle>
          <p className="-mt-2 mb-4 text-sm text-slate-500 dark:text-slate-400">
            {data?.waiter
              ? `${data.waiter.full_name || data.waiter.username || 'Serveur'} · `
              : ''}
            Actualisation automatique toutes les 10 secondes (temps réel dès qu'il est connecté).
          </p>
        </div>
        <Button
          variant="secondary"
          className="flex items-center gap-2"
          onClick={() => {
            void meQ.refetch();
            if (canManage && view === 'manager') void overviewQ.refetch();
          }}
        >
          <Icon name="check" className="h-4 w-4" />
          Actualiser
        </Button>
      </div>

      {canManage && (
        <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Choix de la vue des tâches">
          <Button
            variant={view === 'mine' ? 'primary' : 'secondary'}
            className="rounded-full px-4"
            onClick={() => setView('mine')}
          >
            Mes tâches
          </Button>
          <Button
            variant={view === 'manager' ? 'primary' : 'secondary'}
            className="rounded-full px-4"
            onClick={() => setView('manager')}
          >
            Vue manager — toutes les tâches par serveur
          </Button>
        </div>
      )}

      {info && (
        <p className="mb-4 rounded-xl bg-green-50 p-3 text-sm text-green-800 dark:bg-green-950 dark:text-green-200" role="status">
          {info}
        </p>
      )}
      {actionError && (
        <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">
          {actionError}
        </p>
      )}

      {view === 'mine' && (
        <>
          {meQ.isPending && <Spinner text="Chargement de vos tâches…" />}
          {meQ.isError && <ErrorState error={meQ.error} onRetry={() => meQ.refetch()} />}
          {data && (
            <>
              <div className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-5">
                {countCards.map((c) => (
                  <Card key={c.label} className="transition hover:-translate-y-0.5 hover:shadow-lift">
                    <p className="text-sm text-slate-500 dark:text-slate-400">{c.label}</p>
                    <p className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">{c.value}</p>
                  </Card>
                ))}
              </div>
              {renderWaiterSections(data, false)}
              {renderUnassignedPool(data.unassigned_pool ?? [], false)}
            </>
          )}
        </>
      )}

      {view === 'manager' && canManage && (
        <>
          {overviewQ.isPending && <Spinner text="Chargement des tâches de tous les serveurs…" />}
          {overviewQ.isError && <ErrorState error={overviewQ.error} onRetry={() => overviewQ.refetch()} />}
          {overviewQ.data && (
            <>
              {renderUnassignedPool(overviewQ.data.unassigned_pool ?? [], true)}
              {(overviewQ.data.waiters ?? []).length === 0 && (
                <Card className="mt-6">
                  <EmptyState text="Aucun serveur n'a de tâches pour le moment." />
                </Card>
              )}
              {(overviewQ.data.waiters ?? []).map((entry) => {
                const c = entry.counts;
                const chips = [
                  `Tables : ${c?.tables ?? entry.tables?.length ?? 0}`,
                  `QR à confirmer : ${c?.qr_to_confirm ?? entry.qr_to_confirm?.length ?? 0}`,
                  `Prêts à servir : ${c?.ready_to_serve ?? entry.ready_to_serve?.length ?? 0}`,
                  `Commandes actives : ${c?.active_orders ?? entry.active_orders?.length ?? 0}`,
                  `Réservations : ${c?.reservations ?? entry.reservations_to_seat?.length ?? 0}`,
                ];
                return (
                  <div key={entry.waiter.id} className="mt-8">
                    <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 pb-2 dark:border-slate-800">
                      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-sm font-bold text-white">
                        {(entry.waiter.full_name || entry.waiter.username || '?').trim().charAt(0).toUpperCase()}
                      </span>
                      <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                        {entry.waiter.full_name || entry.waiter.username || `Serveur #${entry.waiter.id}`}
                      </h2>
                      {entry.waiter.username && entry.waiter.full_name && (
                        <span className="text-sm text-slate-500 dark:text-slate-400">@{entry.waiter.username}</span>
                      )}
                      <span className="flex flex-wrap gap-1.5">
                        {chips.map((chip) => <Badge key={chip} tone="indigo">{chip}</Badge>)}
                      </span>
                    </div>
                    {renderWaiterSections(entry, true)}
                  </div>
                );
              })}
            </>
          )}
        </>
      )}
    </div>
  );
}
