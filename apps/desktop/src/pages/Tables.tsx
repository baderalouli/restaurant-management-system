import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type { RestaurantTable, TableStatus } from '../api/types';
import { useAuth } from '../stores/auth';
import { TABLE_STATUS_LABELS } from '../lib/format';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, PageTitle, Select, Spinner } from '../components/ui';

const TONE: Record<TableStatus, 'green' | 'amber' | 'blue' | 'red' | 'stone'> = {
  FREE: 'green', OCCUPIED: 'amber', RESERVED: 'blue', BILL_REQUESTED: 'red', OUT_OF_SERVICE: 'stone',
};

export default function Tables() {
  const queryClient = useQueryClient();
  const has = useAuth((s) => s.hasPermission);
  const canManage = has('tables.manage');
  const canAssign = has('tables.assign') || canManage;
  const [error, setError] = useState<string | null>(null);
  const [newArea, setNewArea] = useState('');
  const [form, setForm] = useState<{ area_id: string; name: string; capacity: string } | null>(null);

  const areasQ = useQuery({ queryKey: ['areas'], queryFn: api.areas });
  const tablesQ = useQuery({ queryKey: ['tables'], queryFn: api.tables, refetchInterval: 15_000 });
  const staffQ = useQuery({ queryKey: ['staff'], queryFn: api.staff });
  const staffName = (id: number | null) => staffQ.data?.find((s) => s.id === id)?.full_name ?? '—';

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['tables'] });
    queryClient.invalidateQueries({ queryKey: ['areas'] });
  };
  const onError = (e: unknown) => setError(e instanceof Error ? e.message : 'Action impossible.');
  const onOk = () => { setError(null); invalidate(); };

  const areaMut = useMutation({ mutationFn: () => api.createArea(newArea.trim()),
    onSuccess: () => { setNewArea(''); onOk(); }, onError });
  const tableMut = useMutation({
    mutationFn: (f: { area_id: string; name: string; capacity: string }) =>
      api.createTable({ area_id: Number(f.area_id), name: f.name.trim(), capacity: Number(f.capacity) }),
    onSuccess: () => { setForm(null); onOk(); }, onError });
  const statusMut = useMutation({
    mutationFn: (v: { t: RestaurantTable; status: TableStatus }) => api.setTableStatus(v.t.id, v.status),
    onSuccess: onOk, onError });
  const waiterMut = useMutation({
    mutationFn: (v: { t: RestaurantTable; waiter_id: number | null }) =>
      api.updateTable(v.t.id, { waiter_id: v.waiter_id }),
    onSuccess: onOk, onError });
  const deleteMut = useMutation({ mutationFn: (t: RestaurantTable) => api.deleteTable(t.id),
    onSuccess: onOk, onError });

  function onSubmit(e: FormEvent) { e.preventDefault(); if (form) tableMut.mutate(form); }

  return (
    <div>
      <PageTitle>Plan de salle — Tables</PageTitle>
      {error && <p className="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">{error}</p>}

      {canManage && (
        <Card className="mb-4">
          <div className="flex flex-wrap items-end gap-2">
            <div>
              <Label>Nouvelle zone (salle, terrasse…)</Label>
              <Input value={newArea} onChange={(e) => setNewArea(e.target.value)} placeholder="Ex. Terrasse" className="max-w-xs" />
            </div>
            <Button variant="secondary" disabled={areaMut.isPending || newArea.trim() === ''} onClick={() => areaMut.mutate()}>
              Ajouter la zone
            </Button>
            <Button onClick={() => setForm({ area_id: String(areasQ.data?.[0]?.id ?? ''), name: '', capacity: '4' })}>
              Nouvelle table
            </Button>
          </div>
          {form && (
            <form onSubmit={onSubmit} className="mt-4 grid gap-3 md:grid-cols-4">
              <div>
                <Label>Zone</Label>
                <Select value={form.area_id} onChange={(e) => setForm({ ...form, area_id: e.target.value })} className="w-full" required>
                  {(areasQ.data ?? []).map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
                </Select>
              </div>
              <div>
                <Label>Nom de la table</Label>
                <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Ex. T7" required />
              </div>
              <div>
                <Label>Capacité (personnes)</Label>
                <Input type="number" min="1" max="100" value={form.capacity}
                       onChange={(e) => setForm({ ...form, capacity: e.target.value })} required />
              </div>
              <div className="flex items-end gap-2">
                <Button type="submit" disabled={tableMut.isPending}>Enregistrer</Button>
                <Button type="button" variant="secondary" onClick={() => setForm(null)}>Annuler</Button>
              </div>
            </form>
          )}
        </Card>
      )}

      {(areasQ.isPending || tablesQ.isPending) && <Spinner />}
      {tablesQ.isError && <ErrorState error={tablesQ.error} onRetry={() => tablesQ.refetch()} />}
      {tablesQ.data && tablesQ.data.length === 0 && <EmptyState text="Aucune table. Créez une zone puis des tables." />}

      {(areasQ.data ?? []).map((area) => {
        const tables = (tablesQ.data ?? []).filter((t) => t.area_id === area.id);
        if (tables.length === 0) return null;
        return (
          <section key={area.id} className="mb-6">
            <h2 className="mb-3 text-lg font-semibold">{area.name}</h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              {tables.map((t) => (
                <Card key={t.id}>
                  <div className="flex items-center justify-between">
                    <p className="text-lg font-bold">{t.name}</p>
                    <Badge tone={TONE[t.status]}>{TABLE_STATUS_LABELS[t.status]}</Badge>
                  </div>
                  <p className="mt-1 text-sm text-stone-500 dark:text-stone-400">
                    {t.capacity} personnes · Serveur : {staffName(t.waiter_id)}
                    {t.active_order_id && <> · Commande #{t.active_order_id} en cours</>}
                  </p>
                  {canAssign && (
                    <div className="mt-3 space-y-2">
                      <Select value={t.waiter_id ?? ''} className="w-full"
                              onChange={(e) => waiterMut.mutate({ t, waiter_id: e.target.value === '' ? null : Number(e.target.value) })}>
                        <option value="">Sans serveur assigné</option>
                        {(staffQ.data ?? []).map((s) => <option key={s.id} value={s.id}>{s.full_name}</option>)}
                      </Select>
                      <div className="flex flex-wrap gap-1">
                        {(['FREE', 'RESERVED', 'BILL_REQUESTED'] as TableStatus[]).map((st) => (
                          <Button key={st} variant="secondary" className="px-2 py-1 text-xs"
                                  disabled={statusMut.isPending || t.status === st}
                                  onClick={() => statusMut.mutate({ t, status: st })}>
                            {TABLE_STATUS_LABELS[st]}
                          </Button>
                        ))}
                        {canManage && (
                          <Button variant="danger" className="px-2 py-1 text-xs" disabled={deleteMut.isPending}
                                  onClick={() => deleteMut.mutate(t)}>Supprimer</Button>
                        )}
                      </div>
                    </div>
                  )}
                </Card>
              ))}
            </div>
          </section>
        );
      })}
    </div>
  );
}
