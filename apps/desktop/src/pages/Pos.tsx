import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, ApiError } from '../api/client';
import type { CreateOrderPayload, Order, OrderType, Product } from '../api/types';
import { formatMAD, ORDER_TYPE_LABELS, STATUS_LABELS } from '../lib/format';
import { generateIdempotencyKey, offlineQueue, type QueuedOrder } from '../lib/offlineQueue';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, PageTitle, Select, Spinner } from '../components/ui';
import { Icon, type IconName } from '../components/icons';
import { categoryFallback, productImageUrl } from '../lib/productImage';
import { useAuth } from '../stores/auth';

function categoryIcon(name: string): IconName {
  const c = name.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  if (c.includes('entree')) return 'entrees';
  if (c.includes('plat')) return 'plats';
  if (c.includes('dessert')) return 'desserts';
  if (c.includes('boisson')) return 'boissons';
  return 'products';
}

interface CartLine {
  product: Product;
  quantity: number;
}

export default function Pos() {
  const queryClient = useQueryClient();
  const user = useAuth((s) => s.user);
  const isWaiter = (user?.roles ?? []).some((r) => {
    const role = r.toUpperCase();
    return role.includes('WAITER') || role.includes('SERVEUR');
  });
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
  const [info, setInfo] = useState<string | null>(null);
  const [barcode, setBarcode] = useState('');
  const [queue, setQueue] = useState<QueuedOrder[]>(() => offlineQueue.list());
  const [syncing, setSyncing] = useState(false);
  const syncingRef = useRef(false);

  const refreshQueue = useCallback(() => setQueue(offlineQueue.list()), []);

  const syncOffline = useCallback(async () => {
    if (syncingRef.current) return;
    if (offlineQueue.counts().pending === 0) { refreshQueue(); return; }
    syncingRef.current = true;
    setSyncing(true);
    try {
      const res = await offlineQueue.syncQueue((entry) => api.createOrder(entry.payload));
      refreshQueue();
      if (res.synced > 0) {
        setInfo(`${res.synced} commande(s) hors-ligne synchronisée(s).`);
        queryClient.invalidateQueries({ queryKey: ['orders'] });
        queryClient.invalidateQueries({ queryKey: ['dashboard'] });
        queryClient.invalidateQueries({ queryKey: ['tables'] });
        queryClient.invalidateQueries({ queryKey: ['tasks'] });
      }
      if (res.conflicts > 0) {
        setActionError(`${res.conflicts} commande(s) en conflit — vérifiez la file ci-dessous.`);
      } else if (res.stopped && res.remaining > 0) {
        setInfo(`Hors-ligne : ${res.remaining} commande(s) toujours en attente de synchronisation.`);
      }
    } finally {
      syncingRef.current = false;
      setSyncing(false);
    }
  }, [queryClient, refreshQueue]);

  // Synchronisation automatique à l'ouverture et au retour du réseau.
  useEffect(() => {
    void syncOffline();
    const onOnline = () => void syncOffline();
    window.addEventListener('online', onOnline);
    return () => window.removeEventListener('online', onOnline);
  }, [syncOffline]);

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
    mutationFn: (payload: CreateOrderPayload) => api.createOrder(payload),
    onSuccess: (order) => {
      setCreated(order);
      setCart(new Map());
      setActionError(null);
      setInfo(null);
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      queryClient.invalidateQueries({ queryKey: ['dashboard'] });
      queryClient.invalidateQueries({ queryKey: ['tables'] });
      queryClient.invalidateQueries({ queryKey: ['tasks'] });
    },
    onError: (e, payload) => {
      // Hors-ligne (serveur injoignable) : mise en file, sauf remise
      // (les remises sont bloquées hors-ligne, voir docs/offline-sync-design.md).
      if (e instanceof ApiError && e.status === 0) {
        if ((payload.discount_percent ?? 0) > 0) {
          setActionError(
            'Hors-ligne : les commandes avec remise ne peuvent pas être mises en file. '
            + 'Retirez la remise ou réessayez quand le serveur sera joignable. Le panier est conservé.',
          );
          return;
        }
        offlineQueue.enqueue(payload);
        refreshQueue();
        const pending = offlineQueue.counts().pending;
        setCart(new Map());
        setCreated(null);
        setActionError(null);
        setInfo(`Hors-ligne : commande mise en file (${pending} en attente). Elle sera envoyée dès le retour du serveur.`);
        return;
      }
      setActionError(e instanceof Error ? e.message : 'Création impossible.');
    },
  });

  function submitOrder() {
    createMut.mutate({
      order_type: orderType,
      ...(orderType === 'DINE_IN' && tableId !== '' ? { table_id: tableId } : {}),
      ...(customerName.trim() ? { customer_name: customerName.trim() } : {}),
      ...(discount !== '' && Number(discount) > 0 ? { discount_percent: Number(discount) } : {}),
      idempotency_key: generateIdempotencyKey(),
      items: lines.map((l) => ({ product_id: l.product.id, quantity: l.quantity })),
    });
  }

  const barcodeMut = useMutation({
    mutationFn: (code: string) => api.barcodeLookup(code),
    onSuccess: (res) => {
      if (!res.product) {
        setActionError(
          `Code-barres inconnu : ${res.code}${res.checksum_valid ? '' : ' (somme de contrôle invalide)'}.`,
        );
        return;
      }
      if (!res.product.is_available) {
        setActionError(`Produit indisponible : ${res.product.name}.`);
        return;
      }
      add(res.product);
      setBarcode('');
      setActionError(null);
      setInfo(`Ajouté au panier : ${res.product.name}.`);
    },
    onError: (e) => setActionError(e instanceof Error ? e.message : 'Recherche du code-barres impossible.'),
  });

  const categoryName = (id: number | null) =>
    (categoriesQ.data ?? []).find((c) => c.id === id)?.name;
  const pendingCount = queue.filter((e) => e.status === 'pending').length;
  const conflicts = queue.filter((e) => e.status === 'conflict');
  const selectableTables = (tablesQ.data ?? []).filter((t) => t.status !== 'OUT_OF_SERVICE');
  const myTables = isWaiter && user
    ? selectableTables.filter((t) => t.waiter_id === user.id)
    : [];
  const otherTables = isWaiter && user
    ? selectableTables.filter((t) => t.waiter_id !== user.id)
    : selectableTables;
  const tableOption = (t: (typeof selectableTables)[number]) => (
    <option key={t.id} value={t.id}>
      {t.name}{t.area_name ? ` (${t.area_name})` : ''} — {t.capacity} places
      {t.status === 'OCCUPIED' ? ' · occupée' : ''}
    </option>
  );

  const transitionMut = useMutation({
    mutationFn: (to: 'CONFIRMED' | 'SENT_TO_KITCHEN') => api.transition(created!.id, to),
    onSuccess: (order) => {
      setCreated(order);
      setActionError(null);
      queryClient.invalidateQueries({ queryKey: ['orders'] });
      queryClient.invalidateQueries({ queryKey: ['tasks'] });
    },
    onError: (e) => setActionError(e instanceof Error ? e.message : 'Action impossible.'),
  });

  return (
    <div>
      <PageTitle>Point de vente</PageTitle>
      {queue.length > 0 && (
        <div className="mb-4 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-200" role="status">
          <div className="flex flex-wrap items-center gap-3">
            <strong>File hors-ligne :</strong>
            <span>{pendingCount} en attente · {conflicts.length} en conflit</span>
            <Button variant="secondary" disabled={syncing || pendingCount === 0} onClick={() => void syncOffline()}>
              {syncing ? 'Synchronisation…' : 'Synchroniser'}
            </Button>
          </div>
          {conflicts.length > 0 && (
            <ul className="mt-3 space-y-2">
              {conflicts.map((entry) => (
                <li key={entry.id} className="flex flex-wrap items-center gap-2">
                  <span>
                    Commande du {new Date(entry.created_at).toLocaleString('fr-MA')} —{' '}
                    {entry.payload.items.length} ligne(s) : {entry.error ?? 'conflit'}
                  </span>
                  <Button
                    variant="danger"
                    className="px-2 py-0.5"
                    onClick={() => { offlineQueue.remove(entry.id); refreshQueue(); }}
                  >
                    Abandonner
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {info && (
        <p className="mb-4 rounded-xl bg-green-50 p-3 text-sm text-green-800 dark:bg-green-950 dark:text-green-200" role="status">
          {info}
        </p>
      )}
      <div className="grid gap-4 lg:grid-cols-[1fr_360px]">
        <div>
          <form
            className="mb-3 flex flex-wrap gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              const code = barcode.trim();
              if (code) barcodeMut.mutate(code);
            }}
          >
            <Input
              placeholder="Code-barres : scanner ou saisir puis Entrée…"
              value={barcode}
              onChange={(e) => setBarcode(e.target.value)}
              className="max-w-sm"
              autoComplete="off"
            />
            <Button type="submit" variant="secondary" disabled={barcodeMut.isPending || barcode.trim() === ''}>
              {barcodeMut.isPending ? 'Recherche…' : 'Ajouter par code-barres'}
            </Button>
          </form>
          <div className="mb-3 flex flex-wrap gap-2">
            <div className="relative w-full max-w-xs">
              <Icon name="search" className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <Input
                placeholder="Rechercher un produit…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="pl-9"
              />
            </div>
            <Button variant={categoryId === undefined ? 'primary' : 'secondary'} className="flex items-center gap-2 rounded-full px-4" onClick={() => setCategoryId(undefined)}>
              <Icon name="tables" className="h-4 w-4" />
              Toutes catégories
            </Button>
            {(categoriesQ.data ?? []).map((c) => (
              <Button key={c.id} variant={categoryId === c.id ? 'primary' : 'secondary'} className="flex items-center gap-2 rounded-full px-4" onClick={() => setCategoryId(c.id)}>
                <Icon name={categoryIcon(c.name)} className="h-4 w-4" />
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
                className="group overflow-hidden rounded-2xl border border-slate-100 bg-white text-left shadow-soft transition hover:-translate-y-0.5 hover:shadow-lift disabled:cursor-not-allowed disabled:opacity-60 dark:border-slate-800 dark:bg-slate-900"
              >
                <img
                  src={productImageUrl(p.image_url, categoryName(p.category_id))}
                  onError={(e) => { e.currentTarget.src = categoryFallback(categoryName(p.category_id)); }}
                  alt={p.name}
                  loading="eager"
                  className="h-28 w-full object-cover"
                />
                <span className="block p-3">
                  <span className="block font-semibold leading-snug">{p.name}</span>
                  <span className="mt-1 flex items-center justify-between gap-2">
                    <span className="text-base font-bold text-indigo-600 dark:text-indigo-400">{formatMAD(p.price)}</span>
                    {p.is_available
                      ? <Badge tone="green">Disponible</Badge>
                      : <Badge tone="red">Indisponible</Badge>}
                  </span>
                </span>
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
                    <img
                      src={productImageUrl(l.product.image_url, categoryName(l.product.category_id))}
                      onError={(e) => { e.currentTarget.src = categoryFallback(categoryName(l.product.category_id)); }}
                      alt=""
                      className="h-10 w-10 shrink-0 rounded-xl object-cover"
                    />
                    <span className="min-w-0 flex-1 truncate">{l.product.name}</span>
                    <Button variant="secondary" className="px-2 py-0.5" onClick={() => setQty(l.product.id, l.quantity - 1)}>−</Button>
                    <span className="w-6 text-center">{l.quantity}</span>
                    <Button variant="secondary" className="px-2 py-0.5" onClick={() => setQty(l.product.id, l.quantity + 1)}>+</Button>
                    <span className="w-24 text-right">{formatMAD(Number(l.product.price) * l.quantity)}</span>
                  </li>
                ))}
              </ul>
            )}
            <div className="mt-3 space-y-3 border-t border-slate-200 pt-3 dark:border-slate-800">
              {isWaiter && (
                <p className="rounded-xl bg-indigo-50 p-3 text-sm text-indigo-900 dark:bg-indigo-950 dark:text-indigo-200">
                  Commande pour le client — elle vous sera assignée
                </p>
              )}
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
                    {isWaiter ? (
                      <>
                        <optgroup label="Mes tables">
                          {myTables.length > 0
                            ? myTables.map(tableOption)
                            : <option value="" disabled>Aucune table assignée</option>}
                        </optgroup>
                        <optgroup label="Autres tables">
                          {otherTables.map(tableOption)}
                        </optgroup>
                      </>
                    ) : (
                      selectableTables.map(tableOption)
                    )}
                  </Select>
                  {tablesQ.isError && <p className="mt-1 text-xs text-slate-500">Tables indisponibles pour votre rôle.</p>}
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
                <span className="text-slate-500 dark:text-slate-400">Estimation (avant taxes/remise, non définitive)</span>
                <strong>{formatMAD(estimate)}</strong>
              </p>
              {actionError && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">{actionError}</p>}
              <Button className="w-full" disabled={lines.length === 0 || createMut.isPending} onClick={submitOrder}>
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
                <Link to="/commandes" className="rounded-xl bg-slate-200 px-3 py-2 text-sm font-medium text-slate-900 transition hover:bg-slate-300 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700">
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
