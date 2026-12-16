import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type { PurchaseOrder } from '../api/types';
import { formatMAD, formatDateTime } from '../lib/format';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, PageTitle, Select, Spinner } from '../components/ui';
import { useAuth } from '../stores/auth';

const PO_STATUS: Record<string, string> = {
  DRAFT: 'Brouillon', SENT: 'Envoyée', PARTIALLY_RECEIVED: 'Partiellement reçue',
  RECEIVED: 'Reçue', CANCELLED: 'Annulée',
};

interface DraftLine { ingredient_id: number; quantity: string; unit_cost: string }

export default function Suppliers() {
  const qc = useQueryClient();
  const hasPermission = useAuth((s) => s.hasPermission);
  const canManageSuppliers = hasPermission('suppliers.manage');
  const canManagePurchases = hasPermission('purchases.manage');
  const [error, setError] = useState<string | null>(null);
  const [supForm, setSupForm] = useState({ name: '', contact_name: '', phone: '', email: '' });
  const [poSupplier, setPoSupplier] = useState<number | ''>('');
  const [poLines, setPoLines] = useState<DraftLine[]>([]);
  const [receiveFor, setReceiveFor] = useState<PurchaseOrder | null>(null);
  const [receiveQty, setReceiveQty] = useState<Record<number, string>>({});

  const suppliersQ = useQuery({ queryKey: ['suppliers'], queryFn: api.suppliers });
  const purchasesQ = useQuery({ queryKey: ['purchases'], queryFn: api.purchases });
  const ingredientsQ = useQuery({ queryKey: ['ingredients', false], queryFn: () => api.ingredients(false) });

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ['suppliers'] });
    qc.invalidateQueries({ queryKey: ['purchases'] });
    qc.invalidateQueries({ queryKey: ['ingredients'] });
    qc.invalidateQueries({ queryKey: ['movements'] });
  };
  const onErr = (e: unknown) => setError(e instanceof Error ? e.message : 'Action impossible.');

  const createSupMut = useMutation({
    mutationFn: () => api.createSupplier({
      name: supForm.name.trim(),
      ...(supForm.contact_name.trim() ? { contact_name: supForm.contact_name.trim() } : {}),
      ...(supForm.phone.trim() ? { phone: supForm.phone.trim() } : {}),
      ...(supForm.email.trim() ? { email: supForm.email.trim() } : {}),
    }),
    onSuccess: () => { setSupForm({ name: '', contact_name: '', phone: '', email: '' }); setError(null); invalidate(); },
    onError: onErr,
  });
  const createPoMut = useMutation({
    mutationFn: () => api.createPurchase({
      supplier_id: poSupplier,
      items: poLines.map((l) => ({
        ingredient_id: l.ingredient_id, quantity: Number(l.quantity), unit_cost: Number(l.unit_cost),
      })),
    }),
    onSuccess: () => { setPoLines([]); setError(null); invalidate(); },
    onError: onErr,
  });
  const actionMut = useMutation({
    mutationFn: ({ id, action }: { id: number; action: 'send' | 'cancel' }) => api.purchaseAction(id, action),
    onSuccess: () => { setError(null); invalidate(); },
    onError: onErr,
  });
  const receiveMut = useMutation({
    mutationFn: () => api.receivePurchase(receiveFor!.id,
      Object.entries(receiveQty).filter(([, v]) => Number(v) > 0)
        .map(([item_id, v]) => ({ item_id: Number(item_id), quantity: Number(v) }))),
    onSuccess: () => { setReceiveFor(null); setReceiveQty({}); setError(null); invalidate(); },
    onError: onErr,
  });

  return (
    <div>
      <PageTitle>Fournisseurs &amp; achats</PageTitle>
      {error && <p className="mb-3 rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">{error}</p>}

      <h2 className="mb-2 text-lg font-semibold">Fournisseurs</h2>
      {suppliersQ.isPending && <Spinner />}
      {suppliersQ.isError && <ErrorState error={suppliersQ.error} onRetry={() => suppliersQ.refetch()} />}
      {suppliersQ.data && suppliersQ.data.length === 0 && <EmptyState text="Aucun fournisseur." />}
      <div className="mb-4 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {(suppliersQ.data ?? []).map((s) => (
          <Card key={s.id}>
            <h3 className="font-semibold">{s.name}</h3>
            <dl className="mt-1 space-y-1 text-sm">
              {s.contact_name && <div className="flex justify-between"><dt>Contact</dt><dd>{s.contact_name}</dd></div>}
              {s.phone && <div className="flex justify-between"><dt>Téléphone</dt><dd>{s.phone}</dd></div>}
              {s.email && <div className="flex justify-between"><dt>E-mail</dt><dd>{s.email}</dd></div>}
            </dl>
          </Card>
        ))}
      </div>
      {canManageSuppliers && (
        <Card className="mb-6">
          <h3 className="mb-3 font-semibold">Nouveau fournisseur</h3>
          <div className="grid gap-3 sm:grid-cols-4">
            <div><Label>Nom *</Label><Input value={supForm.name} onChange={(e) => setSupForm({ ...supForm, name: e.target.value })} /></div>
            <div><Label>Contact</Label><Input value={supForm.contact_name} onChange={(e) => setSupForm({ ...supForm, contact_name: e.target.value })} /></div>
            <div><Label>Téléphone</Label><Input value={supForm.phone} onChange={(e) => setSupForm({ ...supForm, phone: e.target.value })} /></div>
            <div><Label>E-mail</Label><Input value={supForm.email} onChange={(e) => setSupForm({ ...supForm, email: e.target.value })} /></div>
          </div>
          <Button className="mt-3" disabled={!supForm.name.trim() || createSupMut.isPending} onClick={() => createSupMut.mutate()}>
            Ajouter le fournisseur
          </Button>
        </Card>
      )}

      <h2 className="mb-2 text-lg font-semibold">Bons de commande</h2>
      {canManagePurchases && (
        <Card className="mb-4">
          <h3 className="mb-3 font-semibold">Nouveau bon de commande</h3>
          <div className="mb-3 max-w-sm">
            <Label>Fournisseur</Label>
            <Select value={poSupplier} className="w-full"
              onChange={(e) => setPoSupplier(e.target.value ? Number(e.target.value) : '')}>
              <option value="">— Choisir —</option>
              {(suppliersQ.data ?? []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </Select>
          </div>
          <div className="space-y-2">
            {poLines.map((line, idx) => (
              <div key={idx} className="grid gap-2 sm:grid-cols-[1fr_140px_160px_auto]">
                <Select value={line.ingredient_id} className="w-full"
                  onChange={(e) => setPoLines(poLines.map((l, i) => i === idx ? { ...l, ingredient_id: Number(e.target.value) } : l))}>
                  {(ingredientsQ.data ?? []).map((ing) => (
                    <option key={ing.id} value={ing.id}>{ing.name} ({ing.unit})</option>
                  ))}
                </Select>
                <Input type="number" min="0" step="0.001" placeholder="Quantité" value={line.quantity}
                  onChange={(e) => setPoLines(poLines.map((l, i) => i === idx ? { ...l, quantity: e.target.value } : l))} />
                <Input type="number" min="0" step="0.01" placeholder="Coût unitaire MAD" value={line.unit_cost}
                  onChange={(e) => setPoLines(poLines.map((l, i) => i === idx ? { ...l, unit_cost: e.target.value } : l))} />
                <Button variant="danger" onClick={() => setPoLines(poLines.filter((_, i) => i !== idx))}>Retirer</Button>
              </div>
            ))}
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button variant="secondary" disabled={!ingredientsQ.data?.length}
              onClick={() => setPoLines([...poLines, { ingredient_id: ingredientsQ.data![0].id, quantity: '', unit_cost: '' }])}>
              + Ajouter une ligne
            </Button>
            <Button disabled={!poSupplier || poLines.length === 0 || poLines.some((l) => !l.quantity || l.unit_cost === '') || createPoMut.isPending}
              onClick={() => createPoMut.mutate()}>
              Créer le bon de commande
            </Button>
          </div>
        </Card>
      )}

      {purchasesQ.isPending && <Spinner />}
      {purchasesQ.data && purchasesQ.data.length === 0 && <EmptyState text="Aucun bon de commande." />}
      <div className="space-y-3">
        {(purchasesQ.data ?? []).map((po) => (
          <Card key={po.id}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-semibold">{po.order_number} — {po.supplier_name}</h3>
              <Badge tone={po.status === 'RECEIVED' ? 'green' : po.status === 'CANCELLED' ? 'red' : 'amber'}>
                {PO_STATUS[po.status] ?? po.status}
              </Badge>
            </div>
            <p className="mt-1 text-sm text-slate-500">{formatDateTime(po.created_at)} · Total : <strong>{formatMAD(po.total)}</strong></p>
            <ul className="mt-2 space-y-1 text-sm">
              {po.items.map((it) => (
                <li key={it.id} className="flex justify-between">
                  <span>{it.ingredient_name} — reçu {it.quantity_received} / {it.quantity_ordered} {it.unit}</span>
                  <span>{formatMAD(it.line_total)}</span>
                </li>
              ))}
            </ul>
            {canManagePurchases && (
              <div className="mt-3 flex flex-wrap gap-2">
                {po.status === 'DRAFT' && (
                  <Button onClick={() => actionMut.mutate({ id: po.id, action: 'send' })}>Envoyer au fournisseur</Button>
                )}
                {(po.status === 'SENT' || po.status === 'PARTIALLY_RECEIVED') && (
                  <Button onClick={() => { setReceiveFor(po); setReceiveQty({}); }}>Réceptionner</Button>
                )}
                {(po.status === 'DRAFT' || po.status === 'SENT') && (
                  <Button variant="danger" onClick={() => actionMut.mutate({ id: po.id, action: 'cancel' })}>Annuler</Button>
                )}
              </div>
            )}
            {receiveFor?.id === po.id && (
              <div className="mt-3 border-t border-slate-100 pt-3 dark:border-slate-800">
                <h4 className="mb-2 font-medium">Quantités reçues (la réception met le stock à jour)</h4>
                <div className="space-y-2">
                  {po.items.map((it) => (
                    <div key={it.id} className="grid items-center gap-2 sm:grid-cols-[1fr_160px]">
                      <span className="text-sm">{it.ingredient_name} (reste {Number(it.quantity_ordered) - Number(it.quantity_received)} {it.unit})</span>
                      <Input type="number" min="0" step="0.001" value={receiveQty[it.id] ?? ''}
                        onChange={(e) => setReceiveQty({ ...receiveQty, [it.id]: e.target.value })} />
                    </div>
                  ))}
                </div>
                <div className="mt-3 flex gap-2">
                  <Button disabled={receiveMut.isPending || !Object.values(receiveQty).some((v) => Number(v) > 0)}
                    onClick={() => receiveMut.mutate()}>Valider la réception</Button>
                  <Button variant="secondary" onClick={() => setReceiveFor(null)}>Annuler</Button>
                </div>
              </div>
            )}
          </Card>
        ))}
      </div>
    </div>
  );
}
