import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import { useAuth } from '../stores/auth';
import type { Order, OrderStatus, PaymentMethod, Receipt } from '../api/types';
import {
  ALL_STATUSES, formatDateTime, formatMAD, NEXT_STATUSES, ORDER_TYPE_LABELS,
  PAYMENT_METHOD_LABELS, paymentStatusLabel, STATUS_LABELS, TRANSITION_LABELS,
} from '../lib/format';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, PageTitle, Select, Spinner } from '../components/ui';
import { printJobMessage } from './Settings';

function statusTone(status: OrderStatus): 'stone' | 'amber' | 'green' | 'red' | 'blue' {
  if (status === 'COMPLETED' || status === 'READY') return 'green';
  if (status === 'CANCELLED') return 'red';
  if (status === 'PREPARING' || status === 'SENT_TO_KITCHEN') return 'amber';
  if (status === 'CONFIRMED' || status === 'SERVED') return 'blue';
  return 'stone';
}

function ReceiptView({ receipt, order }: { receipt: Receipt; order: Order }) {
  // Affichage tolérant : champs connus du reçu, sinon repli sur la commande.
  const str = (k: string) => (receipt[k] !== undefined && receipt[k] !== null ? String(receipt[k]) : undefined);
  const items = Array.isArray(receipt.items) ? (receipt.items as Record<string, unknown>[]) : null;
  return (
    <div className="print-area rounded-xl border border-dashed border-slate-400 p-4 text-sm dark:border-slate-600">
      <p className="text-center font-bold">Restaurant Manager</p>
      <p className="text-center">Reçu — Commande {str('order_number') ?? order.order_number}</p>
      <p className="text-center">{formatDateTime(str('created_at') ?? order.created_at)}</p>
      <hr className="my-2 border-dashed" />
      <ul>
        {(items ?? order.items.map((i) => ({ ...i }) as Record<string, unknown>)).map((it, idx) => (
          <li key={idx} className="flex justify-between">
            <span>{String(it.quantity ?? '')} × {String(it.product_name ?? it.name ?? '')}</span>
            <span>{formatMAD(it.line_total as string | number | undefined)}</span>
          </li>
        ))}
      </ul>
      <hr className="my-2 border-dashed" />
      <p className="flex justify-between"><span>Sous-total</span><span>{formatMAD((receipt.subtotal as string) ?? order.subtotal)}</span></p>
      <p className="flex justify-between"><span>Taxes</span><span>{formatMAD((receipt.tax_total as string) ?? order.tax_total)}</span></p>
      <p className="flex justify-between"><span>Remise</span><span>−{formatMAD((receipt.discount_total as string) ?? order.discount_total)}</span></p>
      <p className="flex justify-between font-bold"><span>Total</span><span>{formatMAD((receipt.total as string) ?? order.total)}</span></p>
      <p className="flex justify-between"><span>Payé</span><span>{formatMAD((receipt.amount_paid as string) ?? order.amount_paid)}</span></p>
      <p className="mt-2 text-center">Merci de votre visite !</p>
    </div>
  );
}

function OrderDetail({ orderId }: { orderId: number }) {
  const queryClient = useQueryClient();
  const [cancelReason, setCancelReason] = useState<string | null>(null);
  const [method, setMethod] = useState<PaymentMethod>('CASH');
  const [amount, setAmount] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const canRefund = useAuth((s) => s.hasPermission)('payments.refund');
  const canPrint = useAuth((s) => s.hasPermission)('hardware.print');
  const [printMsg, setPrintMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [refund, setRefund] = useState<{ amount: string; method: 'CASH' | 'CARD'; reason: string } | null>(null);

  const q = useQuery({ queryKey: ['order', orderId], queryFn: () => api.order(orderId) });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['orders'] });
    queryClient.invalidateQueries({ queryKey: ['order', orderId] });
    queryClient.invalidateQueries({ queryKey: ['dashboard'] });
  };
  const onError = (e: unknown) => setError(e instanceof Error ? e.message : 'Action impossible.');

  const transitionMut = useMutation({
    mutationFn: ({ to, reason }: { to: OrderStatus; reason?: string }) => api.transition(orderId, to, reason),
    onSuccess: () => { setError(null); setCancelReason(null); invalidate(); },
    onError,
  });
  const paymentMut = useMutation({
    mutationFn: () => api.addPayment(orderId, method, Number(amount)),
    onSuccess: () => { setError(null); setAmount(''); invalidate(); },
    onError,
  });
  const refundMut = useMutation({
    mutationFn: () => api.refundOrder(orderId, Number(refund?.amount), refund?.method ?? 'CASH', refund?.reason.trim() ?? ''),
    onSuccess: () => { setError(null); setRefund(null); invalidate(); },
    onError,
  });
  const printMut = useMutation({
    mutationFn: (kind: 'receipt' | 'kitchen') =>
      kind === 'receipt' ? api.printOrderReceipt(orderId) : api.printOrderKitchen(orderId),
    onSuccess: (job) => setPrintMsg(printJobMessage(job)),
    onError: (e) => setPrintMsg({ ok: false, text: e instanceof Error ? e.message : 'Impression impossible.' }),
  });
  const receiptMut = useMutation({
    mutationFn: () => api.receipt(orderId),
    onSuccess: (r) => { setError(null); setReceipt(r); },
    onError,
  });

  if (q.isPending) return <Spinner />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const order = q.data;
  const remaining = Number(order.total) - Number(order.amount_paid);
  const next = NEXT_STATUSES[order.status];

  return (
    <Card>
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-bold">Commande {order.order_number}</h2>
        <Badge tone={statusTone(order.status)}>{STATUS_LABELS[order.status]}</Badge>
        <Badge>{paymentStatusLabel(order.payment_status)}</Badge>
        {order.source === 'QR' && <Badge tone="blue">Commande QR</Badge>}
      </div>
      <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
        {ORDER_TYPE_LABELS[order.order_type]}
        {order.table_number ? ` · Table ${order.table_number}` : ''}
        {order.customer_name ? ` · ${order.customer_name}` : ''}
        {' · '}{formatDateTime(order.created_at)}
      </p>

      <ul className="mt-3 divide-y divide-slate-200 text-sm dark:divide-slate-800">
        {order.items.map((it, i) => (
          <li key={i} className="flex justify-between py-2">
            <span>{it.quantity} × {it.product_name} <span className="text-slate-500">({formatMAD(it.unit_price)})</span></span>
            <span>{formatMAD(it.line_total)}</span>
          </li>
        ))}
      </ul>
      <dl className="mt-3 space-y-1 border-t border-slate-200 pt-3 text-sm dark:border-slate-800">
        <div className="flex justify-between"><dt>Sous-total</dt><dd>{formatMAD(order.subtotal)}</dd></div>
        <div className="flex justify-between"><dt>Taxes</dt><dd>{formatMAD(order.tax_total)}</dd></div>
        <div className="flex justify-between"><dt>Remise</dt><dd>−{formatMAD(order.discount_total)}</dd></div>
        <div className="flex justify-between font-bold"><dt>Total</dt><dd>{formatMAD(order.total)}</dd></div>
        <div className="flex justify-between"><dt>Payé</dt><dd>{formatMAD(order.amount_paid)}</dd></div>
        <div className="flex justify-between"><dt>Reste à payer</dt><dd>{formatMAD(Math.max(remaining, 0))}</dd></div>
      </dl>

      {error && <p className="mt-3 rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">{error}</p>}

      {next.length > 0 && (
        <div className="mt-4">
          <h3 className="mb-2 text-sm font-semibold">Actions</h3>
          <div className="flex flex-wrap gap-2">
            {next.filter((s) => s !== 'CANCELLED').map((s) => (
              <Button key={s} disabled={transitionMut.isPending} onClick={() => transitionMut.mutate({ to: s })}>
                {TRANSITION_LABELS[s] ?? STATUS_LABELS[s]}
              </Button>
            ))}
            {next.includes('CANCELLED') && cancelReason === null && (
              <Button variant="danger" onClick={() => setCancelReason('')}>Annuler la commande</Button>
            )}
          </div>
          {cancelReason !== null && (
            <div className="mt-3 space-y-2">
              <Label>Motif d'annulation</Label>
              <Input value={cancelReason} onChange={(e) => setCancelReason(e.target.value)} placeholder="Ex. client parti" />
              <div className="flex gap-2">
                <Button
                  variant="danger"
                  disabled={transitionMut.isPending || cancelReason.trim() === ''}
                  onClick={() => transitionMut.mutate({ to: 'CANCELLED', reason: cancelReason.trim() })}
                >
                  Confirmer l'annulation
                </Button>
                <Button variant="secondary" onClick={() => setCancelReason(null)}>Retour</Button>
              </div>
            </div>
          )}
        </div>
      )}

      {order.status !== 'CANCELLED' && remaining > 0 && (
        <div className="mt-4 border-t border-slate-200 pt-4 dark:border-slate-800">
          <h3 className="mb-2 text-sm font-semibold">Encaisser (paiement partiel / partagé possible)</h3>
          <div className="flex flex-wrap items-end gap-2">
            <div>
              <Label>Moyen de paiement</Label>
              <Select value={method} onChange={(e) => setMethod(e.target.value as PaymentMethod)}>
                {(Object.keys(PAYMENT_METHOD_LABELS) as PaymentMethod[]).map((m) => (
                  <option key={m} value={m}>{PAYMENT_METHOD_LABELS[m]}</option>
                ))}
              </Select>
            </div>
            <div>
              <Label>Montant (MAD)</Label>
              <Input type="number" min="0" step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder={remaining.toFixed(2)} className="w-36" />
            </div>
            <Button variant="secondary" onClick={() => setAmount(remaining.toFixed(2))}>Solde restant</Button>
            <Button disabled={paymentMut.isPending || !(Number(amount) > 0)} onClick={() => paymentMut.mutate()}>
              {paymentMut.isPending ? 'Encaissement…' : 'Encaisser'}
            </Button>
          </div>
        </div>
      )}

      {canRefund && order.status !== 'CANCELLED' && Number(order.amount_paid) > 0 && (
        <div className="mt-4 border-t border-slate-200 pt-4 dark:border-slate-800">
          <h3 className="mb-2 text-sm font-semibold">Remboursement</h3>
          {!refund ? (
            <Button variant="danger" onClick={() => setRefund({ amount: '', method: 'CASH', reason: '' })}>
              Rembourser…
            </Button>
          ) : (
            <div>
              <div className="flex flex-wrap items-end gap-2">
                <div>
                  <Label>Moyen de remboursement</Label>
                  <Select value={refund.method} onChange={(e) => setRefund({ ...refund, method: e.target.value as 'CASH' | 'CARD' })}>
                    <option value="CASH">{PAYMENT_METHOD_LABELS.CASH}</option>
                    <option value="CARD">{PAYMENT_METHOD_LABELS.CARD}</option>
                  </Select>
                </div>
                <div>
                  <Label>Montant (MAD)</Label>
                  <Input type="number" min="0" step="0.01" value={refund.amount}
                         onChange={(e) => setRefund({ ...refund, amount: e.target.value })}
                         placeholder={Number(order.amount_paid).toFixed(2)} className="w-36" />
                </div>
                <div className="min-w-44 flex-1">
                  <Label>Motif</Label>
                  <Input value={refund.reason} onChange={(e) => setRefund({ ...refund, reason: e.target.value })}
                         placeholder="Ex. plat retourné" />
                </div>
              </div>
              <div className="mt-3 flex gap-2">
                <Button variant="danger"
                        disabled={refundMut.isPending || !(Number(refund.amount) > 0)
                          || Number(refund.amount) > Number(order.amount_paid) || refund.reason.trim() === ''}
                        onClick={() => refundMut.mutate()}>
                  {refundMut.isPending ? 'Remboursement…' : 'Confirmer le remboursement'}
                </Button>
                <Button variant="secondary" onClick={() => setRefund(null)}>Retour</Button>
              </div>
            </div>
          )}
        </div>
      )}

      <div className="mt-4 border-t border-slate-200 pt-4 dark:border-slate-800">
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" disabled={receiptMut.isPending} onClick={() => receiptMut.mutate()}>
            {receiptMut.isPending ? 'Chargement du reçu…' : 'Afficher le reçu'}
          </Button>
          {receipt && <Button onClick={() => window.print()}>Imprimer le reçu</Button>}
          {canPrint && (
            <>
              <Button variant="secondary" disabled={printMut.isPending} onClick={() => printMut.mutate('receipt')}>
                Ticket caisse (imprimante)
              </Button>
              <Button variant="secondary" disabled={printMut.isPending} onClick={() => printMut.mutate('kitchen')}>
                Ticket cuisine (imprimante)
              </Button>
            </>
          )}
        </div>
        {printMsg && (
          <p
            role="alert"
            className={`mt-3 rounded-xl p-3 text-sm ${printMsg.ok ? 'bg-green-50 text-green-800 dark:bg-green-950 dark:text-green-200' : 'bg-red-50 text-red-800 dark:bg-red-950 dark:text-red-200'}`}
          >
            {printMsg.text}
          </p>
        )}
        {receipt && <div className="mt-3 max-w-sm"><ReceiptView receipt={receipt} order={order} /></div>}
      </div>
    </Card>
  );
}

export default function Orders() {
  const [status, setStatus] = useState<OrderStatus | ''>('');
  const [selected, setSelected] = useState<number | null>(null);
  const q = useQuery({
    queryKey: ['orders', status],
    queryFn: () => api.orders(status || undefined),
  });

  return (
    <div>
      <PageTitle>Commandes</PageTitle>
      <div className="mb-4 flex items-center gap-2">
        <Label>Filtrer par statut</Label>
        <Select value={status} onChange={(e) => setStatus(e.target.value as OrderStatus | '')}>
          <option value="">Tous les statuts</option>
          {ALL_STATUSES.map((s) => (
            <option key={s} value={s}>{STATUS_LABELS[s]}</option>
          ))}
        </Select>
        <Button variant="secondary" onClick={() => q.refetch()}>Actualiser</Button>
      </div>
      <div className="grid gap-4 lg:grid-cols-[1fr_1fr]">
        <div>
          {q.isPending && <Spinner />}
          {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
          {q.data && q.data.length === 0 && <EmptyState text="Aucune commande pour ce filtre." />}
          <ul className="space-y-2">
            {(q.data ?? []).map((o) => (
              <li key={o.id}>
                <button
                  onClick={() => setSelected(o.id)}
                  className={`w-full rounded-xl border bg-white p-3 text-left shadow-soft dark:bg-slate-900 ${
                    selected === o.id ? 'border-indigo-500' : 'border-slate-200 dark:border-slate-800'
                  }`}
                >
                  <span className="flex items-center justify-between">
                    <strong>{o.order_number}</strong>
                    <Badge tone={statusTone(o.status)}>{STATUS_LABELS[o.status]}</Badge>
                  </span>
                  <span className="mt-1 flex items-center justify-between text-sm text-slate-500 dark:text-slate-400">
                    <span>{ORDER_TYPE_LABELS[o.order_type]}{o.table_number ? ` · Table ${o.table_number}` : ''} · {formatDateTime(o.created_at)}</span>
                    <span className="font-medium text-slate-900 dark:text-slate-100">{formatMAD(o.total)}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>
        <div>
          {selected === null ? (
            <Card><EmptyState text="Sélectionnez une commande pour voir le détail, encaisser ou imprimer le reçu." /></Card>
          ) : (
            <OrderDetail key={selected} orderId={selected} />
          )}
        </div>
      </div>
    </div>
  );
}
