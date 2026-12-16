import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type { Reservation } from '../api/types';
import { useAuth } from '../stores/auth';
import { RESERVATION_STATUS_LABELS, formatDateTime } from '../lib/format';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, PageTitle, Select, Spinner } from '../components/ui';

const TONE: Record<string, 'green' | 'amber' | 'blue' | 'red' | 'stone'> = {
  PENDING: 'amber', CONFIRMED: 'blue', SEATED: 'green', CANCELLED: 'red', NO_SHOW: 'stone',
};

export default function Reservations() {
  const queryClient = useQueryClient();
  const canManage = useAuth((s) => s.hasPermission)('reservations.manage');
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState<{ customer_name: string; phone: string; party_size: string;
    starts_at: string; ends_at: string; table_id: string; notes: string } | null>(null);

  const reservationsQ = useQuery({ queryKey: ['reservations'], queryFn: api.reservations });
  const tablesQ = useQuery({ queryKey: ['tables'], queryFn: api.tables });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['reservations'] });
    queryClient.invalidateQueries({ queryKey: ['tables'] });
    queryClient.invalidateQueries({ queryKey: ['orders'] });
  };
  const onError = (e: unknown) => setError(e instanceof Error ? e.message : 'Action impossible.');
  const onOk = () => { setError(null); invalidate(); };

  const createMut = useMutation({
    mutationFn: (f: NonNullable<typeof form>) => api.createReservation({
      customer_name: f.customer_name.trim(), phone: f.phone.trim() || null,
      party_size: Number(f.party_size),
      starts_at: new Date(f.starts_at).toISOString(), ends_at: new Date(f.ends_at).toISOString(),
      table_id: f.table_id === '' ? null : Number(f.table_id), notes: f.notes.trim() || null,
    }),
    onSuccess: () => { setForm(null); onOk(); }, onError });
  const transitionMut = useMutation({
    mutationFn: (v: { r: Reservation; status: string }) => api.reservationTransition(v.r.id, v.status),
    onSuccess: onOk, onError });

  function onSubmit(e: FormEvent) { e.preventDefault(); if (form) createMut.mutate(form); }

  return (
    <div>
      <PageTitle>Réservations</PageTitle>
      {error && <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">{error}</p>}

      {canManage && !form && (
        <Button className="mb-4" onClick={() => setForm({ customer_name: '', phone: '', party_size: '2',
          starts_at: '', ends_at: '', table_id: '', notes: '' })}>
          Nouvelle réservation
        </Button>
      )}
      {form && canManage && (
        <Card className="mb-4">
          <form onSubmit={onSubmit} className="grid gap-3 md:grid-cols-3">
            <div><Label>Nom du client</Label>
              <Input value={form.customer_name} onChange={(e) => setForm({ ...form, customer_name: e.target.value })} required /></div>
            <div><Label>Téléphone</Label>
              <Input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></div>
            <div><Label>Nombre de personnes</Label>
              <Input type="number" min="1" max="100" value={form.party_size}
                     onChange={(e) => setForm({ ...form, party_size: e.target.value })} required /></div>
            <div><Label>Début</Label>
              <Input type="datetime-local" value={form.starts_at}
                     onChange={(e) => setForm({ ...form, starts_at: e.target.value })} required /></div>
            <div><Label>Fin</Label>
              <Input type="datetime-local" value={form.ends_at}
                     onChange={(e) => setForm({ ...form, ends_at: e.target.value })} required /></div>
            <div><Label>Table</Label>
              <Select value={form.table_id} onChange={(e) => setForm({ ...form, table_id: e.target.value })} className="w-full">
                <option value="">À assigner plus tard</option>
                {(tablesQ.data ?? []).map((t) => (
                  <option key={t.id} value={t.id}>{t.area_name} — {t.name} ({t.capacity} pers.)</option>
                ))}
              </Select></div>
            <div className="md:col-span-3"><Label>Notes</Label>
              <Input value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></div>
            <div className="flex gap-2">
              <Button type="submit" disabled={createMut.isPending}>Enregistrer</Button>
              <Button type="button" variant="secondary" onClick={() => setForm(null)}>Annuler</Button>
            </div>
          </form>
        </Card>
      )}

      {reservationsQ.isPending && <Spinner />}
      {reservationsQ.isError && <ErrorState error={reservationsQ.error} onRetry={() => reservationsQ.refetch()} />}
      {reservationsQ.data && reservationsQ.data.length === 0 && <EmptyState text="Aucune réservation." />}
      {reservationsQ.data && reservationsQ.data.length > 0 && (
        <Card className="overflow-x-auto p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-left dark:border-slate-800">
                <th className="p-3">Client</th><th className="p-3">Personnes</th><th className="p-3">Table</th>
                <th className="p-3">Début</th><th className="p-3">Fin</th><th className="p-3">Statut</th>
                {canManage && <th className="p-3">Actions</th>}
              </tr>
            </thead>
            <tbody>
              {reservationsQ.data.map((r) => (
                <tr key={r.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800">
                  <td className="p-3 font-medium">{r.customer_name}
                    {r.phone && <span className="block text-xs text-slate-500">{r.phone}</span>}</td>
                  <td className="p-3">{r.party_size}</td>
                  <td className="p-3">{r.table_name ?? '—'}</td>
                  <td className="p-3">{formatDateTime(r.starts_at)}</td>
                  <td className="p-3">{formatDateTime(r.ends_at)}</td>
                  <td className="p-3"><Badge tone={TONE[r.status]}>{RESERVATION_STATUS_LABELS[r.status]}</Badge></td>
                  {canManage && (
                    <td className="p-3">
                      <div className="flex flex-wrap gap-1">
                        {r.status === 'PENDING' && (
                          <Button variant="secondary" className="px-2 py-1 text-xs" disabled={transitionMut.isPending}
                                  onClick={() => transitionMut.mutate({ r, status: 'CONFIRMED' })}>Confirmer</Button>)}
                        {r.status === 'CONFIRMED' && (
                          <Button className="px-2 py-1 text-xs" disabled={transitionMut.isPending}
                                  onClick={() => transitionMut.mutate({ r, status: 'SEATED' })}>Installer (ouvrir commande)</Button>)}
                        {(r.status === 'PENDING' || r.status === 'CONFIRMED') && (
                          <>
                            <Button variant="secondary" className="px-2 py-1 text-xs" disabled={transitionMut.isPending}
                                    onClick={() => transitionMut.mutate({ r, status: 'NO_SHOW' })}>Absent</Button>
                            <Button variant="danger" className="px-2 py-1 text-xs" disabled={transitionMut.isPending}
                                    onClick={() => transitionMut.mutate({ r, status: 'CANCELLED' })}>Annuler</Button>
                          </>)}
                      </div>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}
