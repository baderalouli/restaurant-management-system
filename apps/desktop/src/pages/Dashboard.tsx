import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import { formatMAD } from '../lib/format';
import { Card, EmptyState, ErrorState, PageTitle, Spinner } from '../components/ui';

export default function Dashboard() {
  const q = useQuery({ queryKey: ['dashboard'], queryFn: api.dashboard });

  return (
    <div>
      <PageTitle>Tableau de bord</PageTitle>
      {q.isPending && <Spinner />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && (
        <>
          <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
            <Card>
              <p className="text-sm text-stone-500 dark:text-stone-400">Chiffre d'affaires du jour</p>
              <p className="mt-1 text-2xl font-bold">{formatMAD(q.data.today_revenue)}</p>
            </Card>
            <Card>
              <p className="text-sm text-stone-500 dark:text-stone-400">Commandes du jour</p>
              <p className="mt-1 text-2xl font-bold">{q.data.today_orders}</p>
            </Card>
            <Card>
              <p className="text-sm text-stone-500 dark:text-stone-400">Panier moyen</p>
              <p className="mt-1 text-2xl font-bold">{formatMAD(q.data.average_order_value)}</p>
            </Card>
            <Card>
              <p className="text-sm text-stone-500 dark:text-stone-400">Commandes actives</p>
              <p className="mt-1 text-2xl font-bold">{q.data.active_orders}</p>
            </Card>
          </div>
          <Card className="mt-4">
            <h2 className="mb-3 font-semibold">Produits populaires</h2>
            {q.data.popular_products.length === 0 ? (
              <EmptyState text="Aucune vente enregistrée pour le moment." />
            ) : (
              <ul className="divide-y divide-stone-200 dark:divide-stone-800">
                {q.data.popular_products.map((p) => (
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
