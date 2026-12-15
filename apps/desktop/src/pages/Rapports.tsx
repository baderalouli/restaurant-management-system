import { useState, type FormEvent, type ReactNode } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { api, downloadReport } from '../api/client';
import { PAYMENT_METHOD_LABELS, formatDate, formatMAD } from '../lib/format';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, PageTitle, Spinner } from '../components/ui';

function toDateInput(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

function SummaryCard({ label, value }: { label: string; value: string }) {
  return (
    <Card>
      <p className="text-sm text-stone-500 dark:text-stone-400">{label}</p>
      <p className="mt-1 text-xl font-bold">{value}</p>
    </Card>
  );
}

function ReportTable({ title, head, children, empty }: {
  title: string; head: string[]; children: ReactNode; empty: boolean;
}) {
  return (
    <section>
      <h3 className="mb-2 font-bold">{title}</h3>
      {empty ? (
        <Card><EmptyState text="Aucune donnée sur la période sélectionnée." /></Card>
      ) : (
        <Card className="overflow-x-auto p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-stone-200 text-left dark:border-stone-800">
                {head.map((h) => <th key={h} className="p-3">{h}</th>)}
              </tr>
            </thead>
            <tbody>{children}</tbody>
          </table>
        </Card>
      )}
    </section>
  );
}

const rowCls = 'border-b border-stone-100 last:border-0 dark:border-stone-800';

export default function Rapports() {
  const today = new Date();
  const [draft, setDraft] = useState({
    date_from: toDateInput(new Date(today.getFullYear(), today.getMonth(), today.getDate() - 29)),
    date_to: toDateInput(today),
  });
  const [range, setRange] = useState(draft);
  const [error, setError] = useState<string | null>(null);

  const salesQ = useQuery({
    queryKey: ['report-sales', range.date_from, range.date_to],
    queryFn: () => api.salesReport(range.date_from, range.date_to),
  });
  const taxQ = useQuery({
    queryKey: ['report-tax', range.date_from, range.date_to],
    queryFn: () => api.taxReport(range.date_from, range.date_to),
  });
  const inventoryQ = useQuery({ queryKey: ['report-inventory'], queryFn: api.inventoryReport });

  const downloadMut = useMutation({
    mutationFn: (kind: 'csv' | 'pdf') => downloadReport(kind, range.date_from, range.date_to),
    onSuccess: () => setError(null),
    onError: (e: unknown) => setError(e instanceof Error ? e.message : 'Téléchargement impossible.'),
  });

  function onApply(e: FormEvent) {
    e.preventDefault();
    if (draft.date_from && draft.date_to && draft.date_from <= draft.date_to) setRange(draft);
  }
  const rangeInvalid = !draft.date_from || !draft.date_to || draft.date_from > draft.date_to;
  const sales = salesQ.data;
  const tax = taxQ.data;
  const inventory = inventoryQ.data;

  return (
    <div>
      <PageTitle>Rapports</PageTitle>
      {error && <p className="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">{error}</p>}

      <Card className="mb-4">
        <form onSubmit={onApply} className="flex flex-wrap items-end gap-2">
          <div>
            <Label>Du</Label>
            <Input type="date" required className="w-44" value={draft.date_from}
                   onChange={(e) => setDraft({ ...draft, date_from: e.target.value })} />
          </div>
          <div>
            <Label>Au</Label>
            <Input type="date" required className="w-44" value={draft.date_to}
                   onChange={(e) => setDraft({ ...draft, date_to: e.target.value })} />
          </div>
          <Button type="submit" disabled={rangeInvalid}>Appliquer la période</Button>
          <Button type="button" variant="secondary" disabled={downloadMut.isPending}
                  onClick={() => downloadMut.mutate('csv')}>
            {downloadMut.isPending ? 'Téléchargement…' : 'Exporter CSV'}
          </Button>
          <Button type="button" variant="secondary" disabled={downloadMut.isPending}
                  onClick={() => downloadMut.mutate('pdf')}>
            {downloadMut.isPending ? 'Téléchargement…' : 'Exporter PDF'}
          </Button>
        </form>
        {rangeInvalid && (
          <p className="mt-2 text-sm text-red-700 dark:text-red-400">
            La date de début doit être antérieure ou égale à la date de fin.
          </p>
        )}
        <p className="mt-2 text-sm text-stone-500 dark:text-stone-400">
          Période affichée : du {formatDate(range.date_from)} au {formatDate(range.date_to)}.
        </p>
      </Card>

      <h2 className="mb-3 text-lg font-bold">Ventes</h2>
      {salesQ.isPending && <Spinner />}
      {salesQ.isError && <ErrorState error={salesQ.error} onRetry={() => salesQ.refetch()} />}
      {sales && (
        <>
          <div className="mb-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
            <SummaryCard label="Commandes" value={String(sales.orders_count)} />
            <SummaryCard label="Chiffre d'affaires" value={formatMAD(sales.revenue)} />
            <SummaryCard label="Panier moyen" value={formatMAD(sales.average_order)} />
            <SummaryCard label="Taxes" value={formatMAD(sales.tax_total)} />
            <SummaryCard label="Remises" value={formatMAD(sales.discount_total)} />
            <SummaryCard label="Frais de livraison" value={formatMAD(sales.delivery_fees)} />
          </div>

          <div className="grid items-start gap-4 lg:grid-cols-2">
            <ReportTable title="Ventes par jour" head={['Jour', 'Commandes', 'Chiffre d\'affaires']}
                         empty={sales.by_day.length === 0}>
              {sales.by_day.map((r) => (
                <tr key={r.day} className={rowCls}>
                  <td className="p-3">{formatDate(r.day)}</td>
                  <td className="p-3">{r.orders}</td>
                  <td className="p-3 font-medium">{formatMAD(r.revenue)}</td>
                </tr>
              ))}
            </ReportTable>

            <ReportTable title="Ventes par moyen de paiement" head={['Moyen', 'Paiements', 'Montant']}
                         empty={sales.by_payment_method.length === 0}>
              {sales.by_payment_method.map((r) => (
                <tr key={r.method} className={rowCls}>
                  <td className="p-3">{PAYMENT_METHOD_LABELS[r.method as keyof typeof PAYMENT_METHOD_LABELS] ?? r.method}</td>
                  <td className="p-3">{r.count}</td>
                  <td className="p-3 font-medium">{formatMAD(r.amount)}</td>
                </tr>
              ))}
            </ReportTable>

            <ReportTable title="Ventes par produit" head={['Produit', 'Quantité', 'Chiffre d\'affaires']}
                         empty={sales.by_product.length === 0}>
              {sales.by_product.map((r) => (
                <tr key={r.name} className={rowCls}>
                  <td className="p-3 font-medium">{r.name}</td>
                  <td className="p-3">{r.quantity}</td>
                  <td className="p-3 font-medium">{formatMAD(r.revenue)}</td>
                </tr>
              ))}
            </ReportTable>

            <ReportTable title="Ventes par catégorie" head={['Catégorie', 'Quantité', 'Chiffre d\'affaires']}
                         empty={sales.by_category.length === 0}>
              {sales.by_category.map((r) => (
                <tr key={r.name} className={rowCls}>
                  <td className="p-3 font-medium">{r.name}</td>
                  <td className="p-3">{r.quantity}</td>
                  <td className="p-3 font-medium">{formatMAD(r.revenue)}</td>
                </tr>
              ))}
            </ReportTable>

            <ReportTable title="Ventes par serveur" head={['Serveur', 'Commandes', 'Chiffre d\'affaires']}
                         empty={sales.by_waiter.length === 0}>
              {sales.by_waiter.map((r) => (
                <tr key={r.name} className={rowCls}>
                  <td className="p-3 font-medium">{r.name}</td>
                  <td className="p-3">{r.orders}</td>
                  <td className="p-3 font-medium">{formatMAD(r.revenue)}</td>
                </tr>
              ))}
            </ReportTable>
          </div>
        </>
      )}

      <h2 className="mt-6 mb-3 text-lg font-bold">Taxes (TVA)</h2>
      {taxQ.isPending && <Spinner />}
      {taxQ.isError && <ErrorState error={taxQ.error} onRetry={() => taxQ.refetch()} />}
      {tax && (
        <>
          <div className="mb-4 grid gap-4 sm:grid-cols-2 lg:max-w-xl">
            <SummaryCard label="Base taxable" value={formatMAD(tax.taxable_base)} />
            <SummaryCard label="Total des taxes" value={formatMAD(tax.tax_total)} />
          </div>
          <div className="lg:max-w-xl">
            <ReportTable title="Taxes par taux" head={['Taux', 'Base', 'Taxe']} empty={tax.by_rate.length === 0}>
              {tax.by_rate.map((r) => (
                <tr key={String(r.rate)} className={rowCls}>
                  <td className="p-3">{r.rate} %</td>
                  <td className="p-3">{formatMAD(r.base)}</td>
                  <td className="p-3 font-medium">{formatMAD(r.tax)}</td>
                </tr>
              ))}
            </ReportTable>
          </div>
        </>
      )}

      <h2 className="mt-6 mb-3 text-lg font-bold">Valorisation du stock</h2>
      {inventoryQ.isPending && <Spinner />}
      {inventoryQ.isError && <ErrorState error={inventoryQ.error} onRetry={() => inventoryQ.refetch()} />}
      {inventory && (
        <>
          <div className="mb-4 grid gap-4 sm:grid-cols-2 lg:max-w-xl">
            <SummaryCard label="Valeur totale du stock" value={formatMAD(inventory.total_value)} />
            <SummaryCard label="Articles en stock faible" value={String(inventory.low_stock_count)} />
          </div>
          <ReportTable title="Stock par article"
                       head={['Article', 'Stock actuel', 'Stock minimum', 'Coût unitaire', 'Valeur', 'État']}
                       empty={inventory.items.length === 0}>
            {inventory.items.map((it) => (
              <tr key={it.name} className={rowCls}>
                <td className="p-3 font-medium">{it.name}</td>
                <td className="p-3">{it.current_stock} {it.unit}</td>
                <td className="p-3">{it.min_stock} {it.unit}</td>
                <td className="p-3">{formatMAD(it.unit_cost)}</td>
                <td className="p-3 font-medium">{formatMAD(it.value)}</td>
                <td className="p-3">
                  {it.low_stock
                    ? <Badge tone="red">Stock faible</Badge>
                    : <Badge tone="green">OK</Badge>}
                </td>
              </tr>
            ))}
          </ReportTable>
        </>
      )}
    </div>
  );
}
