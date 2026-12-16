import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import type { DashboardSummary, OrderStatus, PaymentMethod } from '../api/types';
import { formatMAD, PAYMENT_METHOD_LABELS, STATUS_LABELS, TABLE_STATUS_LABELS } from '../lib/format';
import { percentOfTotal, scaleBars, sumValues, toNumber } from '../lib/charts';
import { Badge, Card, EmptyState, ErrorState, PageTitle, Spinner } from '../components/ui';

function dayLabel(day: string): string {
  const d = new Date(`${day}T00:00:00`);
  if (Number.isNaN(d.getTime())) return day;
  return new Intl.DateTimeFormat('fr-MA', { weekday: 'short', day: 'numeric', month: 'short' }).format(d);
}

function HBar({ label, value, percent }: { label: string; value: string; percent: number }) {
  return (
    <div className="flex items-center gap-3 text-sm">
      <span className="w-36 shrink-0 truncate">{label}</span>
      <div className="h-4 flex-1 rounded bg-slate-200 dark:bg-slate-800" role="img" aria-label={`${label} : ${value}`}>
        <div className="h-4 rounded bg-indigo-600" style={{ width: `${percent}%` }} />
      </div>
      <span className="w-32 shrink-0 text-right font-medium">{value}</span>
    </div>
  );
}

function RevenueChart({ data }: { data: DashboardSummary }) {
  const days = data.revenue_last_7_days ?? [];
  if (days.length === 0) return <EmptyState text="Aucune donnée de chiffre d'affaires sur les 7 derniers jours." />;
  const heights = scaleBars(days.map((d) => d.revenue));
  const total = sumValues(days.map((d) => d.revenue));
  return (
    <>
      <div className="flex h-44 gap-2">
        {days.map((d, i) => (
          <div key={d.day} className="flex min-w-0 flex-1 flex-col items-center gap-1">
            <span className="text-xs font-medium">{formatMAD(d.revenue)}</span>
            <div className="flex w-full flex-1 items-end">
              <div
                className="w-full rounded-t bg-indigo-600"
                style={{ height: `${Math.max(heights[i], toNumber(d.revenue) > 0 ? 2 : 0)}%`, minHeight: toNumber(d.revenue) > 0 ? 4 : 1 }}
                role="img"
                aria-label={`${dayLabel(d.day)} : ${formatMAD(d.revenue)}, ${d.orders} commande(s)`}
                title={`${dayLabel(d.day)} — ${formatMAD(d.revenue)} · ${d.orders} commande(s)`}
              />
            </div>
            <span className="truncate text-xs text-slate-500 dark:text-slate-400">{dayLabel(d.day)}</span>
            <span className="text-xs text-slate-400">{d.orders} cmd</span>
          </div>
        ))}
      </div>
      {total === 0 && <p className="mt-2 text-sm text-slate-500 dark:text-slate-400">Aucun revenu enregistré sur les 7 derniers jours.</p>}
    </>
  );
}

export default function Dashboard() {
  const q = useQuery({ queryKey: ['dashboard'], queryFn: api.dashboard });
  const data = q.data;

  const byStatus = data?.orders_by_status ?? [];
  const statusPercents = scaleBars(byStatus.map((s) => s.count));
  const payments = data?.payment_methods_today ?? [];
  const paymentPercents = scaleBars(payments.map((p) => p.amount));
  const tables = data?.tables;
  const lowStock = Array.isArray(data?.low_stock_alerts) ? data.low_stock_alerts : null;
  const lowStockCount = typeof data?.low_stock_alerts === 'number' ? data.low_stock_alerts : lowStock?.length;

  return (
    <div>
      <PageTitle>Tableau de bord</PageTitle>
      {q.isPending && <Spinner />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {data && (
        <>
          <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
            <Card className="transition hover:-translate-y-0.5 hover:shadow-lift">
              <p className="text-sm text-slate-500 dark:text-slate-400">Chiffre d'affaires du jour</p>
              <p className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">{formatMAD(data.today_revenue)}</p>
            </Card>
            <Card className="transition hover:-translate-y-0.5 hover:shadow-lift">
              <p className="text-sm text-slate-500 dark:text-slate-400">Commandes du jour</p>
              <p className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">{data.today_orders}</p>
            </Card>
            <Card className="transition hover:-translate-y-0.5 hover:shadow-lift">
              <p className="text-sm text-slate-500 dark:text-slate-400">Panier moyen</p>
              <p className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">{formatMAD(data.average_order_value)}</p>
            </Card>
            <Card className="transition hover:-translate-y-0.5 hover:shadow-lift">
              <p className="text-sm text-slate-500 dark:text-slate-400">Commandes actives</p>
              <p className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">{data.active_orders}</p>
            </Card>
          </div>

          <Card className="mt-4">
            <h2 className="mb-3 font-semibold">Chiffre d'affaires — 7 derniers jours</h2>
            <RevenueChart data={data} />
          </Card>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <Card>
              <h2 className="mb-3 font-semibold">Commandes par statut</h2>
              {byStatus.length === 0 ? (
                <EmptyState text="Aucune commande enregistrée." />
              ) : (
                <div className="space-y-2">
                  {byStatus.map((s, i) => (
                    <HBar key={s.status} label={STATUS_LABELS[s.status as OrderStatus] ?? s.status} value={String(s.count)} percent={statusPercents[i]} />
                  ))}
                </div>
              )}
            </Card>

            <Card>
              <h2 className="mb-3 font-semibold">Paiements du jour par moyen</h2>
              {payments.length === 0 ? (
                <EmptyState text="Aucun paiement enregistré aujourd'hui." />
              ) : (
                <div className="space-y-2">
                  {payments.map((p, i) => (
                    <HBar
                      key={p.method}
                      label={PAYMENT_METHOD_LABELS[p.method as PaymentMethod] ?? p.method}
                      value={`${formatMAD(p.amount)} (${p.count})`}
                      percent={paymentPercents[i]}
                    />
                  ))}
                </div>
              )}
            </Card>

            <Card>
              <h2 className="mb-3 font-semibold">Occupation des tables</h2>
              {!tables || tables.total === 0 ? (
                <EmptyState text="Aucune table configurée." />
              ) : (
                <>
                  <div
                    className="flex h-5 overflow-hidden rounded bg-slate-200 dark:bg-slate-800"
                    role="img"
                    aria-label={`${tables.occupied} table(s) occupée(s) sur ${tables.total}`}
                  >
                    <div className="bg-indigo-600" style={{ width: `${percentOfTotal(tables.occupied, tables.total)}%` }} />
                    <div className="bg-blue-500" style={{ width: `${percentOfTotal(tables.reserved, tables.total)}%` }} />
                    <div className="bg-red-500" style={{ width: `${percentOfTotal(tables.bill_requested + tables.out_of_service, tables.total)}%` }} />
                  </div>
                  <ul className="mt-3 space-y-1 text-sm">
                    <li className="flex justify-between"><span>{TABLE_STATUS_LABELS.OCCUPIED}</span><strong>{tables.occupied}</strong></li>
                    <li className="flex justify-between"><span>{TABLE_STATUS_LABELS.FREE}</span><strong>{tables.free}</strong></li>
                    <li className="flex justify-between"><span>{TABLE_STATUS_LABELS.RESERVED}</span><strong>{tables.reserved}</strong></li>
                    <li className="flex justify-between"><span>{TABLE_STATUS_LABELS.BILL_REQUESTED}</span><strong>{tables.bill_requested}</strong></li>
                    <li className="flex justify-between"><span>{TABLE_STATUS_LABELS.OUT_OF_SERVICE}</span><strong>{tables.out_of_service}</strong></li>
                    <li className="flex justify-between border-t border-slate-200 pt-1 dark:border-slate-800">
                      <span>Total ({percentOfTotal(tables.occupied, tables.total).toFixed(0)} % occupées)</span>
                      <strong>{tables.total}</strong>
                    </li>
                  </ul>
                </>
              )}
            </Card>

            <Card>
              <h2 className="mb-3 font-semibold">Alertes stock bas{lowStockCount !== undefined ? ` (${lowStockCount})` : ''}</h2>
              {lowStockCount === undefined ? (
                <EmptyState text="Alertes de stock non fournies par le serveur." />
              ) : lowStockCount === 0 ? (
                <EmptyState text="Aucune alerte : tous les stocks sont au-dessus du seuil." />
              ) : lowStock === null ? (
                <p className="text-sm">{lowStockCount} ingrédient(s) sous le seuil minimum — voir l'écran Stock.</p>
              ) : (
                <ul className="divide-y divide-slate-200 dark:divide-slate-800">
                  {lowStock.map((a, i) => (
                    <li key={a.id ?? i} className="flex items-center justify-between py-2 text-sm">
                      <span>{a.name ?? a.ingredient_name ?? 'Ingrédient'}</span>
                      <span className="flex items-center gap-2">
                        {a.current_stock !== undefined && (
                          <span className="text-slate-500 dark:text-slate-400">
                            {a.current_stock}{a.unit ? ` ${a.unit}` : ''}
                            {a.min_stock !== undefined ? ` / seuil ${a.min_stock}` : ''}
                          </span>
                        )}
                        <Badge tone="red">Stock bas</Badge>
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>

          <Card className="mt-4">
            <h2 className="mb-3 font-semibold">Produits populaires</h2>
            {data.popular_products.length === 0 ? (
              <EmptyState text="Aucune vente enregistrée pour le moment." />
            ) : (
              <ul className="divide-y divide-slate-200 dark:divide-slate-800">
                {data.popular_products.map((p) => (
                  <li key={p.name} className="flex items-center justify-between py-2 text-sm">
                    <span>{p.name}</span>
                    <span className="font-medium">{p.quantity_sold} vendu(s)</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
