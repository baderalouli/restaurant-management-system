import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type { Customer } from '../api/types';
import { useAuth } from '../stores/auth';
import { STATUS_LABELS, formatDateTime, formatMAD, paymentStatusLabel } from '../lib/format';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, PageTitle, Spinner } from '../components/ui';

interface CustomerForm { id: number | null; name: string; phone: string; email: string; address: string; notes: string }
const EMPTY_FORM: CustomerForm = { id: null, name: '', phone: '', email: '', address: '', notes: '' };

function CustomerDetailPanel({ customerId }: { customerId: number }) {
  const queryClient = useQueryClient();
  const canAdjust = useAuth((s) => s.hasPermission)('loyalty.adjust');
  const [error, setError] = useState<string | null>(null);
  const [adjust, setAdjust] = useState({ points_delta: '', reason: '' });

  const q = useQuery({ queryKey: ['customer', customerId], queryFn: () => api.customer(customerId) });

  const adjustMut = useMutation({
    mutationFn: () => api.adjustLoyalty(customerId, Number(adjust.points_delta), adjust.reason.trim()),
    onSuccess: () => {
      setError(null);
      setAdjust({ points_delta: '', reason: '' });
      queryClient.invalidateQueries({ queryKey: ['customer', customerId] });
      queryClient.invalidateQueries({ queryKey: ['customers'] });
    },
    onError: (e: unknown) => setError(e instanceof Error ? e.message : 'Action impossible.'),
  });

  if (q.isPending) return <Card><Spinner /></Card>;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />;
  const c = q.data;
  const delta = Number(adjust.points_delta);

  function onAdjust(e: FormEvent) { e.preventDefault(); adjustMut.mutate(); }

  return (
    <Card>
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-bold">{c.name}</h2>
        {!c.is_active && <Badge tone="red">Inactif</Badge>}
        <Badge tone="amber">{c.loyalty_points} points de fidélité</Badge>
      </div>
      <dl className="mt-2 space-y-1 text-sm">
        <div className="flex justify-between"><dt className="text-slate-500 dark:text-slate-400">Téléphone</dt><dd>{c.phone ?? '—'}</dd></div>
        <div className="flex justify-between"><dt className="text-slate-500 dark:text-slate-400">E-mail</dt><dd>{c.email ?? '—'}</dd></div>
        <div className="flex justify-between"><dt className="text-slate-500 dark:text-slate-400">Adresse</dt><dd>{c.address ?? '—'}</dd></div>
        <div className="flex justify-between"><dt className="text-slate-500 dark:text-slate-400">Client depuis</dt><dd>{formatDateTime(c.created_at)}</dd></div>
        <div className="flex justify-between"><dt className="text-slate-500 dark:text-slate-400">Commandes</dt><dd>{c.orders_count}</dd></div>
        <div className="flex justify-between"><dt className="text-slate-500 dark:text-slate-400">Total dépensé</dt><dd className="font-medium">{formatMAD(c.total_spent)}</dd></div>
        {c.notes && <div className="flex justify-between"><dt className="text-slate-500 dark:text-slate-400">Notes</dt><dd>{c.notes}</dd></div>}
      </dl>

      {error && <p className="mt-3 rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">{error}</p>}

      {canAdjust && (
        <form onSubmit={onAdjust} className="mt-4 border-t border-slate-200 pt-4 dark:border-slate-800">
          <h3 className="mb-2 text-sm font-semibold">Ajuster les points de fidélité</h3>
          <div className="flex flex-wrap items-end gap-2">
            <div>
              <Label>Points (+ / −)</Label>
              <Input type="number" step="1" required className="w-28" value={adjust.points_delta}
                     onChange={(e) => setAdjust({ ...adjust, points_delta: e.target.value })} placeholder="Ex. 50 ou -20" />
            </div>
            <div className="min-w-44 flex-1">
              <Label>Motif</Label>
              <Input required value={adjust.reason}
                     onChange={(e) => setAdjust({ ...adjust, reason: e.target.value })}
                     placeholder="Ex. geste commercial" />
            </div>
            <Button type="submit" variant="secondary"
                    disabled={adjustMut.isPending || !Number.isInteger(delta) || delta === 0 || adjust.reason.trim() === ''}>
              {adjustMut.isPending ? 'Ajustement…' : 'Ajuster'}
            </Button>
          </div>
        </form>
      )}

      <h3 className="mt-4 mb-2 border-t border-slate-200 pt-4 text-sm font-semibold dark:border-slate-800">
        Historique des commandes
      </h3>
      {c.orders.length === 0 ? (
        <EmptyState text="Aucune commande pour ce client." />
      ) : (
        <ul className="divide-y divide-slate-100 text-sm dark:divide-slate-800">
          {c.orders.map((o) => (
            <li key={o.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <span>
                <strong>{o.order_number}</strong>
                <span className="block text-xs text-slate-500 dark:text-slate-400">{formatDateTime(o.created_at)}</span>
              </span>
              <span className="flex items-center gap-2">
                <Badge>{STATUS_LABELS[o.status as keyof typeof STATUS_LABELS] ?? o.status}</Badge>
                <Badge tone={o.payment_status === 'PAID' ? 'green' : 'amber'}>{paymentStatusLabel(o.payment_status)}</Badge>
                <span className="font-medium">{formatMAD(o.total)}</span>
              </span>
            </li>
          ))}
        </ul>
      )}

      <h3 className="mt-4 mb-2 border-t border-slate-200 pt-4 text-sm font-semibold dark:border-slate-800">
        Historique des points de fidélité
      </h3>
      {c.loyalty_transactions.length === 0 ? (
        <EmptyState text="Aucune transaction de points pour ce client." />
      ) : (
        <ul className="divide-y divide-slate-100 text-sm dark:divide-slate-800">
          {c.loyalty_transactions.map((t) => (
            <li key={t.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <span>
                {t.reason ?? '—'}
                {t.order_id !== null && <span className="text-slate-500 dark:text-slate-400"> · commande n°{t.order_id}</span>}
                <span className="block text-xs text-slate-500 dark:text-slate-400">{formatDateTime(t.created_at)}</span>
              </span>
              <Badge tone={t.points_delta >= 0 ? 'green' : 'red'}>
                {t.points_delta >= 0 ? '+' : ''}{t.points_delta} pts
              </Badge>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

export default function Clients() {
  const queryClient = useQueryClient();
  const [search, setSearch] = useState('');
  const [submittedSearch, setSubmittedSearch] = useState('');
  const [form, setForm] = useState<CustomerForm | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<Customer | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  const q = useQuery({
    queryKey: ['customers', submittedSearch],
    queryFn: () => api.customers(submittedSearch || undefined),
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['customers'] });
    if (selected !== null) queryClient.invalidateQueries({ queryKey: ['customer', selected] });
  };
  const onError = (e: unknown) => setError(e instanceof Error ? e.message : 'Action impossible.');
  const onOk = () => { setError(null); invalidate(); };

  const saveMut = useMutation({
    mutationFn: (f: CustomerForm) => {
      const payload = {
        name: f.name.trim(), phone: f.phone.trim() || null, email: f.email.trim() || null,
        address: f.address.trim() || null, notes: f.notes.trim() || null,
      };
      return f.id === null ? api.createCustomer(payload) : api.updateCustomer(f.id, payload);
    },
    onSuccess: () => { setForm(null); onOk(); },
    onError,
  });
  const deleteMut = useMutation({
    mutationFn: (c: Customer) => api.deleteCustomer(c.id),
    onSuccess: (_data, c) => {
      setConfirmDelete(null);
      if (selected === c.id) setSelected(null);
      onOk();
    },
    onError,
  });

  function onSearch(e: FormEvent) { e.preventDefault(); setSubmittedSearch(search.trim()); }
  function onSubmit(e: FormEvent) { e.preventDefault(); if (form) saveMut.mutate(form); }
  function startEdit(c: Customer) {
    setForm({
      id: c.id, name: c.name, phone: c.phone ?? '', email: c.email ?? '',
      address: c.address ?? '', notes: c.notes ?? '',
    });
  }

  return (
    <div>
      <PageTitle>Clients</PageTitle>
      {error && <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">{error}</p>}

      <div className="mb-4 flex flex-wrap items-end gap-2">
        <form onSubmit={onSearch} className="flex items-end gap-2">
          <div>
            <Label>Rechercher (nom, téléphone…)</Label>
            <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Ex. Alaoui ou 06…" className="w-64" />
          </div>
          <Button type="submit" variant="secondary">Rechercher</Button>
          {submittedSearch && (
            <Button type="button" variant="ghost" onClick={() => { setSearch(''); setSubmittedSearch(''); }}>
              Réinitialiser
            </Button>
          )}
        </form>
        {!form && <Button onClick={() => setForm({ ...EMPTY_FORM })}>Nouveau client</Button>}
      </div>

      {form && (
        <Card className="mb-4">
          <h2 className="mb-3 text-lg font-bold">{form.id === null ? 'Nouveau client' : 'Modifier le client'}</h2>
          <form onSubmit={onSubmit} className="grid gap-3 md:grid-cols-3">
            <div><Label>Nom *</Label>
              <Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
            <div><Label>Téléphone</Label>
              <Input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></div>
            <div><Label>E-mail</Label>
              <Input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
            <div className="md:col-span-2"><Label>Adresse</Label>
              <Input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} /></div>
            <div><Label>Notes</Label>
              <Input value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></div>
            <div className="flex gap-2">
              <Button type="submit" disabled={saveMut.isPending || form.name.trim() === ''}>
                {saveMut.isPending ? 'Enregistrement…' : 'Enregistrer'}
              </Button>
              <Button type="button" variant="secondary" onClick={() => setForm(null)}>Annuler</Button>
            </div>
          </form>
        </Card>
      )}

      {confirmDelete && (
        <Card className="mb-4 border-red-300 dark:border-red-900">
          <p className="text-sm">Supprimer le client <strong>{confirmDelete.name}</strong> ?</p>
          <div className="mt-3 flex gap-2">
            <Button variant="danger" disabled={deleteMut.isPending} onClick={() => deleteMut.mutate(confirmDelete)}>
              Confirmer la suppression
            </Button>
            <Button variant="secondary" onClick={() => setConfirmDelete(null)}>Retour</Button>
          </div>
        </Card>
      )}

      <div className="grid items-start gap-4 lg:grid-cols-[1.4fr_1fr]">
        <div>
          {q.isPending && <Spinner />}
          {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
          {q.data && q.data.length === 0 && (
            <EmptyState text={submittedSearch ? `Aucun client trouvé pour « ${submittedSearch} ».` : 'Aucun client enregistré.'} />
          )}
          {q.data && q.data.length > 0 && (
            <Card className="overflow-x-auto p-0">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-left dark:border-slate-800">
                    <th className="p-3">Client</th><th className="p-3">Points</th><th className="p-3">Commandes</th>
                    <th className="p-3">Total dépensé</th><th className="p-3">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {q.data.map((c) => (
                    <tr key={c.id}
                        className={`border-b border-slate-100 last:border-0 dark:border-slate-800 ${selected === c.id ? 'bg-indigo-50 dark:bg-indigo-950' : ''}`}>
                      <td className="p-3 font-medium">{c.name}
                        {!c.is_active && <Badge tone="red">Inactif</Badge>}
                        <span className="block text-xs font-normal text-slate-500 dark:text-slate-400">
                          {[c.phone, c.email].filter(Boolean).join(' · ') || '—'}
                        </span></td>
                      <td className="p-3">{c.loyalty_points}</td>
                      <td className="p-3">{c.orders_count}</td>
                      <td className="p-3">{formatMAD(c.total_spent)}</td>
                      <td className="p-3">
                        <div className="flex flex-wrap gap-1">
                          <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => setSelected(c.id)}>Détail</Button>
                          <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => startEdit(c)}>Modifier</Button>
                          <Button variant="danger" className="px-2 py-1 text-xs" onClick={() => setConfirmDelete(c)}>Supprimer</Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}
        </div>
        <div>
          {selected === null ? (
            <Card><EmptyState text="Sélectionnez un client pour voir son historique de commandes et ses points de fidélité." /></Card>
          ) : (
            <CustomerDetailPanel key={selected} customerId={selected} />
          )}
        </div>
      </div>
    </div>
  );
}
