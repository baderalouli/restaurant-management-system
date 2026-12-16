import { useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import { publicApi } from '../api/client';
import type { PublicOrderResult } from '../api/types';
import { formatMAD, STATUS_LABELS } from '../lib/format';
import type { OrderStatus } from '../api/types';
import {
  addToCart, cartEstimate, newIdempotencyKey, setNote, setQuantity, toOrderItems,
  type CartLine,
} from '../lib/qrCart';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, Spinner } from '../components/ui';
import Logo from '../components/Logo';
import { Icon } from '../components/icons';
import { categoryFallback, productImageUrl } from '../lib/productImage';

/** Menu public QR : mobile, sans compte. Le serveur valide tout (prix, stock, table). */
export default function PublicMenu() {
  const { token = '' } = useParams();
  const [cart, setCart] = useState<CartLine[]>([]);
  const [customerName, setCustomerName] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [placed, setPlaced] = useState<PublicOrderResult | null>(null);
  // One idempotency key per checkout attempt: double-taps/retries never duplicate.
  const idempotencyKey = useRef(newIdempotencyKey());

  const menuQ = useQuery({
    queryKey: ['public-menu', token],
    queryFn: () => publicApi.menu(token),
    retry: false,
  });

  const orderMut = useMutation({
    mutationFn: () => publicApi.createOrder({
      token,
      idempotency_key: idempotencyKey.current,
      ...(customerName.trim() ? { customer_name: customerName.trim() } : {}),
      items: toOrderItems(cart),
    }),
    onSuccess: (result) => {
      setPlaced(result);
      setCart([]);
      setError(null);
      idempotencyKey.current = newIdempotencyKey();
      if (result.tracking_token) {
        try { localStorage.setItem('rms_qr_tracking', result.tracking_token); } catch { /* ignore */ }
      }
    },
    onError: (e) => setError(e instanceof Error ? e.message : 'Commande impossible.'),
  });

  const trackingToken = placed?.tracking_token;
  const statusQ = useQuery({
    queryKey: ['public-order-status', trackingToken],
    queryFn: () => publicApi.orderStatus(trackingToken!),
    enabled: Boolean(trackingToken),
    refetchInterval: 10_000,
  });
  useEffect(() => {
    if (statusQ.data && placed) setPlaced((p) => (p ? { ...p, ...statusQ.data, tracking_token: p.tracking_token } : p));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusQ.data?.status]);

  if (menuQ.isPending) return <div className="mx-auto max-w-xl p-4"><Spinner text="Chargement du menu…" /></div>;
  if (menuQ.isError) {
    return (
      <div className="mx-auto max-w-xl p-4">
        <h1 className="mb-3 text-xl font-bold">Menu indisponible</h1>
        <ErrorState error={menuQ.error} />
        <p className="mt-3 text-sm text-slate-500">
          Ce QR code est invalide, expiré ou désactivé. Demandez un nouveau code au personnel.
        </p>
      </div>
    );
  }
  const menu = menuQ.data;

  return (
    <div className="mx-auto max-w-xl p-4 pb-24">
      <header className="mb-5 rounded-3xl bg-gradient-to-br from-indigo-600 via-indigo-800 to-slate-900 p-5 shadow-lift">
        <Logo dark name={menu.restaurant_name} subtitle="Menu — commandez depuis votre téléphone" />
        <p className="mt-3 text-sm text-indigo-100">
          {menu.kind === 'TABLE' ? `Table ${menu.table_name}` : 'Commande à emporter'}
          {menu.requires_staff_confirmation ? ' · confirmation par le personnel' : ' · envoi direct en cuisine'}
        </p>
      </header>

      {placed && (
        <Card className="mb-4 border-green-300 dark:border-green-800">
          <h2 className="flex items-center gap-2 font-semibold"><span className="flex h-6 w-6 items-center justify-center rounded-full bg-green-600 text-white"><Icon name="check" className="h-4 w-4" /></span>Commande {placed.order_number} reçue</h2>
          <p className="mt-1"><Badge tone="amber">{STATUS_LABELS[placed.status as OrderStatus] ?? placed.status}</Badge></p>
          <ul className="mt-2 space-y-1 text-sm">
            {placed.items.map((i, idx) => (
              <li key={idx} className="flex justify-between">
                <span>{i.quantity} × {i.product_name}{i.note ? ` (${i.note})` : ''}</span>
                <span>{formatMAD(i.line_total)}</span>
              </li>
            ))}
          </ul>
          <p className="mt-2 flex justify-between font-bold"><span>Total (taxes incluses)</span><span>{formatMAD(placed.total)}</span></p>
          <p className="mt-1 text-xs text-slate-500">Gardez cette page ouverte pour suivre votre commande. Paiement au comptoir / à table.</p>
        </Card>
      )}

      {menu.categories.map((cat) => (
        <section key={cat.id} className="mb-5">
          <h2 className="mb-2 text-lg font-semibold">{cat.name}</h2>
          <div className="space-y-2">
            {cat.products.map((p) => {
              const line = cart.find((l) => l.productId === p.id);
              return (
                <Card key={p.id} className="p-3 transition hover:shadow-lift">
                  <div className="flex items-center gap-3">
                    <img
                      src={productImageUrl(p.image_url, cat.name)}
                      onError={(e) => { e.currentTarget.src = categoryFallback(cat.name); }}
                      alt={p.name}
                      loading="eager"
                      className="h-20 w-20 shrink-0 rounded-2xl object-cover"
                    />
                    <div className="min-w-0 flex-1">
                      <p className="font-semibold leading-snug">{p.name}</p>
                      {p.description && <p className="text-sm text-slate-500 dark:text-slate-400">{p.description}</p>}
                      <p className="mt-1 text-base font-bold text-indigo-600 dark:text-indigo-400">{formatMAD(p.price)}</p>
                    </div>
                    {line ? (
                      <div className="flex shrink-0 items-center gap-2">
                        <Button variant="secondary" className="h-11 w-11 px-0 text-lg" aria-label={`Retirer un ${p.name}`} onClick={() => setCart(setQuantity(cart, p.id, line.quantity - 1))}>−</Button>
                        <span className="w-6 text-center text-lg font-bold">{line.quantity}</span>
                        <Button className="h-11 w-11 px-0 text-lg" aria-label={`Ajouter un ${p.name}`} onClick={() => setCart(setQuantity(cart, p.id, line.quantity + 1))}>+</Button>
                      </div>
                    ) : (
                      <Button className="flex shrink-0 items-center gap-1.5 px-4 py-3" onClick={() => setCart(addToCart(cart, p))}>
                        <Icon name="plus" className="h-4 w-4" />
                        Ajouter
                      </Button>
                    )}
                  </div>
                  {line && (
                    <Input className="mt-2" placeholder="Note (ex. sans oignon, bien cuit…)"
                      value={line.note} onChange={(e) => setCart(setNote(cart, p.id, e.target.value))} />
                  )}
                </Card>
              );
            })}
          </div>
        </section>
      ))}
      {menu.categories.length === 0 && <EmptyState text="Aucun produit disponible pour le moment." />}

      {cart.length > 0 && (
        <div className="fixed inset-x-0 bottom-0 border-t border-slate-200 bg-white/95 p-4 shadow-lift backdrop-blur dark:border-slate-800 dark:bg-slate-900/95">
          <div className="mx-auto max-w-xl space-y-2">
            <div>
              <Label>Votre nom (optionnel)</Label>
              <Input value={customerName} onChange={(e) => setCustomerName(e.target.value)} />
            </div>
            {error && <p className="rounded-xl bg-red-50 p-2 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">{error}</p>}
            <Button className="w-full py-3 text-base" disabled={orderMut.isPending} onClick={() => orderMut.mutate()}>
              {orderMut.isPending ? 'Envoi…' : `Commander · estimation ${formatMAD(cartEstimate(cart))} (hors taxes)`}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
