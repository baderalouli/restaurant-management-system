import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type { Order, OrderType, Product } from '../api/types';
import { formatMAD, ORDER_TYPE_LABELS, STATUS_LABELS } from '../lib/format';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, PageTitle, Select, Spinner } from '../components/ui';

interface CartLine {
  product: Product;
  quantity: number;
}

export default function Pos() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const [categoryId, setCategoryId] = useState<number | undefined>(undefined);
  const [cart, setCart] = useState<Map<number, CartLine>>(new Map());
  const [orderType, setOrderType] = useState<OrderType>('DINE_IN');
  const [tableId, setTableId] = useState<number | ''>('');
  const tablesQ = useQuery({ queryKey: ['tables'], queryFn: api.tables, retry: false });
  const [customerName, setCustomerName] = useState('');
  const [discount, setDiscount] = useState('');
  const [created, setCreated] = useState<Order | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const categoriesQ = useQuery({ queryKey: ['categories'], queryFn: api.categories });
  const productsQ = useQuery({
    queryKey: ['products', search, categoryId],
    queryFn: () => api.products(search || undefined, categoryId),
  });

  const lines = useMemo(() => [...cart.values()], [cart]);
  // Estimation locale uniquement : les totaux officiels viennent du serveur après création.
  const estimate = lines.reduce((sum, l) => sum + Number(l.product.price) * l.quantity, 0);

  function add(product: Product) {
    setCart((prev) => {
      const next = new Map(prev);
      const line = next.get(product.id);
      next.set(product.id, { product, quantity: (line?.quantity ?? 0) + 1 });
      return next;
    });
  }
  function setQty(id: number, quantity: number) {
    setCart((prev) => {
      const next = new Map(prev);
      const line = next.get(id);
      if (!line) return prev;
      if (quantity <= 0) next.delete(id);
      else next.set(id, { ...line, quantity });
      return next;
    });
  }

  const createMut = useMutation({
    mutationFn: () =>
      api.createOrder({
        order_type: orderType,
        ...(orderType === 'DINE_IN' && tableId !== '' ? { table_id: tableId } : {}),
        ...(customerName.trim() ? { customer_name: customerName.trim() } : {}),
        ...(discount !== '' && Number(discount) > 0 ? { discount_percent: Number(discount) } : {}),
        items: lines.map((l) => ({ product_id: l.product.id, quantity: l.quantity })),
      }),
    onSuccess: (order) => {
      setCreated(order);
      setCart(new Map());
      setActionError(null);
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      queryClient.invalidateQueries({ queryKey: ['tables'] });
    },
    onError: (e) => setActionError(e instanceof Error ? e.message : 'Création impossible.'),
  });

  const transitionMut = useMutation({
    mutationFn: (to: 'CONFIRMED' | 'SENT_TO_KITCHEN') => api.transition(created!.id, to),
    onSuccess: (order) => {
      setCreated(order);
      setActionError(null);
      queryClient.invalidateQueries({ queryKey: ['orders'] });
    },
    onError: (e) => setActionError(e instanceof Error ? e.message : 'Action impossible.'),
  });

  return (
    <div>
      <PageTitle>Point de vente</PageTitle>
      <div className="grid gap-4 lg:grid-cols-[1fr_360px]">
        <div>
          <div className="mb-3 flex flex-wrap gap-2">
            <Input
              placeholder="Rechercher un produit…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="max-w-xs"
            />
            <Button variant={categoryId === undefined ? 'primary' : 'secondary'} onClick={() => setCategoryId(undefined)}>
              Toutes catégories
            </Button>
            {(categoriesQ.data ?? []).map((c) => (
              <Button key={c.id} variant={categoryId === c.id ? 'primary' : 'secondary'} onClick={() => setCategoryId(c.id)}>
                {c.name}
              </Button>
            ))}
          </div>
          {categoriesQ.isError && <ErrorState error={categoriesQ.error} onRetry={() => categoriesQ.refetch()} />}
          {productsQ.isPending && <Spinner />}
          {productsQ.isError && <ErrorState error={productsQ.error} onRetry={() => productsQ.refetch()} />}
          {productsQ.data && productsQ.data.length === 0 && <EmptyState text="Aucun produit trouvé." />}
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-4">
            {(productsQ.data ?? []).map((p) => (
              <button
                key={p.id}
                disabled={!p.is_available}
                onClick={() => add(p)}
                className="rounded-xl border border-stone-200 bg-white p-3 text-left shadow-sm transition hover:border-amber-500 disabled:cursor-not-allowed disabled:opacity-50 dark:border-stone-800 dark:bg-stone-900"
              >
                <span className="block font-medium">{p.name}</span>
                <span className="mt-1 block text-sm text-stone-500 dark:text-stone-400">{formatMAD(p.price)}</span>
                {!p.is_available && <Badge tone="red">Indisponible</Badge>}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-4">
          <Card>
            <h2 className="mb-3 font-semibold">Panier</h2>
            {lines.length === 0 ? (
              <EmptyState text="Panier vide — cliquez sur un produit." />
            ) : (
              <ul className="space-y-2">
                {lines.map((l) => (
                  <li key={l.product.id} className="flex items-center gap-2 text-sm">
                    <span className="min-w-0 flex-1 truncate">{l.product.name}</span>
                    <Button variant="secondary" className="px-2 py-0.5" onClick={() => setQty(l.product.id, l.quantity - 1)}>−</Button>
                    <span className="w-6 text-center">{l.quantity}</span>
                    <Button variant="secondary" className="px-2 py-0.5" onClick={() => setQty(l.product.id, l.quantity + 1)}>+</Button>
                    <span className="w-24 text-right">{formatMAD(Number(l.product.price) * l.quantity)}</span>
                  </li>
                ))}
              </ul>
            )}
            <div className="mt-3 space-y-3 border-t border-stone-200 pt-3 dark:border-stone-800">
              <div>
                <Label>Type de commande</Label>
                <Select value={orderType} onChange={(e) => setOrderType(e.target.value as OrderType)} className="w-full">
                  {(Object.keys(ORDER_TYPE_LABELS) as OrderType[]).map((t) => (
                    <option key={t} value={t}>{ORDER_TYPE_LABELS[t]}</option>
                  ))}
                </Select>
              </div>
              {orderType === 'DINE_IN' && (
                <div>
                  <Label>Table</Label>
                  <Select value={tableId} className="w-full"
                    onChange={(e) => setTableId(e.target.value ? Number(e.target.value) : '')}>
                    <option value="">— Sans table / à choisir —</option>
                    {(tablesQ.data ?? []).filter((t) => t.status !== 'OUT_OF_SERVICE').map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.name}{t.area_name ? ` (${t.area_name})` : ''} — {t.capacity} places
                        {t.status === 'OCCUPIED' ? ' · occupée' : ''}
                      </option>
                    ))}
                  </Select>
                  {tablesQ.isError && <p className="mt-1 text-xs text-stone-500">Tables indisponibles pour votre rôle.</p>}
                </div>
              )}
              <div>
                <Label>Nom du client (optionnel)</Label>
                <Input value={customerName} onChange={(e) => setCustomerName(e.target.value)} />
              </div>
              <div>
                <Label>Remise (%)</Label>
                <Input type="number" min="0" max="100" step="0.5" value={discount} onChange={(e) => setDiscount(e.target.value)} placeholder="0" />
              </div>
              <p className="flex justify-between text-sm">
                <span className="text-stone-500 dark:text-stone-400">Estimation (avant taxes/remise, non définitive)</span>
                <strong>{formatMAD(estimate)}</strong>
              </p>
              {actionError && <p className="rounded-lg bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">{actionError}</p>}
              <Button className="w-full" disabled={lines.length === 0 || createMut.isPending} onClick={() => createMut.mutate()}>
                {createMut.isPending ? 'Création…' : 'Créer la commande'}
              </Button>
            </div>
          </Card>

          {created && (
            <Card>
              <h2 className="font-semibold">Commande {created.order_number}</h2>
              <p className="mt-1"><Badge tone="amber">{STATUS_LABELS[created.status]}</Badge></p>
              <dl className="mt-3 space-y-1 text-sm">
                <div className="flex justify-between"><dt>Sous-total (serveur)</dt><dd>{formatMAD(created.subtotal)}</dd></div>
                <div className="flex justify-between"><dt>Taxes (serveur)</dt><dd>{formatMAD(created.tax_total)}</dd></div>
                <div className="flex justify-between"><dt>Remise (serveur)</dt><dd>−{formatMAD(created.discount_total)}</dd></div>
                <div className="flex justify-between font-bold"><dt>Total (serveur)</dt><dd>{formatMAD(created.total)}</dd></div>
              </dl>
              <div className="mt-3 flex flex-wrap gap-2">
                {created.status === 'DRAFT' && (
                  <Button disabled={transitionMut.isPending} onClick={() => transitionMut.mutate('CONFIRMED')}>Confirmer</Button>
                )}
                {created.status === 'CONFIRMED' && (
                  <Button disabled={transitionMut.isPending} onClick={() => transitionMut.mutate('SENT_TO_KITCHEN')}>Envoyer en cuisine</Button>
                )}
                <Link to="/commandes" className="rounded-lg bg-stone-200 px-3 py-2 text-sm font-medium text-stone-900 hover:bg-stone-300 dark:bg-stone-800 dark:text-stone-100">
                  Voir les commandes
                </Link>
              </div>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
