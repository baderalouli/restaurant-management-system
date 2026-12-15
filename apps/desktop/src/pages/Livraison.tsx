import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type { Delivery, DeliveryStatus, DeliveryZone } from '../api/types';
import { useAuth } from '../stores/auth';
import {
  DELIVERY_NEXT_STATUSES, DELIVERY_STATUS_LABELS, DELIVERY_TRANSITION_LABELS,
  formatDateTime, formatMAD, paymentStatusLabel,
} from '../lib/format';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, PageTitle, Select, Spinner } from '../components/ui';

const ALL_DELIVERY_STATUSES = Object.keys(DELIVERY_STATUS_LABELS) as DeliveryStatus[];
const TONE: Record<string, 'green' | 'amber' | 'blue' | 'red' | 'stone'> = {
  PENDING: 'amber', ASSIGNED: 'blue', PICKED_UP: 'blue', ON_THE_WAY: 'amber',
  DELIVERED: 'green', CANCELLED: 'red', FAILED: 'red',
};

interface ZoneForm { id: number | null; name: string; fee: string; min_order: string; estimated_minutes: string; is_active: boolean }
const EMPTY_ZONE: ZoneForm = { id: null, name: '', fee: '', min_order: '', estimated_minutes: '30', is_active: true };

interface DeliveryForm {
  order_id: string; zone_id: string; address: string; phone: string;
  customer_id: string; driver_id: string; payment_on_delivery: boolean; notes: string;
}
const EMPTY_DELIVERY: DeliveryForm = {
  order_id: '', zone_id: '', address: '', phone: '',
  customer_id: '', driver_id: '', payment_on_delivery: false, notes: '',
};

export default function Livraison() {
  const queryClient = useQueryClient();
  const canManageZones = useAuth((s) => s.hasPermission)('delivery.manage');
  const [error, setError] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<DeliveryStatus | ''>('');
  const [zoneForm, setZoneForm] = useState<ZoneForm | null>(null);
  const [confirmDeleteZone, setConfirmDeleteZone] = useState<DeliveryZone | null>(null);
  const [deliveryForm, setDeliveryForm] = useState<DeliveryForm | null>(null);
  const [assignDriver, setAssignDriver] = useState<Record<number, string>>({});

  const deliveriesQ = useQuery({
    queryKey: ['deliveries', statusFilter],
    queryFn: () => api.deliveries(statusFilter || undefined),
  });
  const zonesQ = useQuery({ queryKey: ['delivery-zones'], queryFn: api.deliveryZones });
  const driversQ = useQuery({ queryKey: ['delivery-drivers'], queryFn: api.deliveryDrivers });
  const customersQ = useQuery({ queryKey: ['customers', ''], queryFn: () => api.customers() });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['deliveries'] });
    queryClient.invalidateQueries({ queryKey: ['delivery-zones'] });
  };
  const onError = (e: unknown) => setError(e instanceof Error ? e.message : 'Action impossible.');
  const onOk = () => { setError(null); invalidate(); };

  const saveZoneMut = useMutation({
    mutationFn: (f: ZoneForm) => {
      const payload = {
        name: f.name.trim(), fee: Number(f.fee), min_order: Number(f.min_order || 0),
        estimated_minutes: Number(f.estimated_minutes), is_active: f.is_active,
      };
      return f.id === null ? api.createDeliveryZone(payload) : api.updateDeliveryZone(f.id, payload);
    },
    onSuccess: () => { setZoneForm(null); onOk(); },
    onError,
  });
  const deleteZoneMut = useMutation({
    mutationFn: (z: DeliveryZone) => api.deleteDeliveryZone(z.id),
    onSuccess: () => { setConfirmDeleteZone(null); onOk(); },
    onError,
  });
  const createDeliveryMut = useMutation({
    mutationFn: (f: DeliveryForm) => api.createDelivery({
      order_id: Number(f.order_id),
      zone_id: f.zone_id === '' ? null : Number(f.zone_id),
      address: f.address.trim() || null,
      phone: f.phone.trim() || null,
      customer_id: f.customer_id === '' ? null : Number(f.customer_id),
      driver_id: f.driver_id === '' ? null : Number(f.driver_id),
      payment_on_delivery: f.payment_on_delivery,
      notes: f.notes.trim() || null,
    }),
    onSuccess: () => { setDeliveryForm(null); onOk(); },
    onError,
  });
  const assignMut = useMutation({
    mutationFn: (v: { delivery: Delivery; driverId: number }) => api.assignDelivery(v.delivery.id, v.driverId),
    onSuccess: onOk,
    onError,
  });
  const transitionMut = useMutation({
    mutationFn: (v: { delivery: Delivery; to: DeliveryStatus }) => api.deliveryTransition(v.delivery.id, v.to),
    onSuccess: onOk,
    onError,
  });

  function onZoneSubmit(e: FormEvent) { e.preventDefault(); if (zoneForm) saveZoneMut.mutate(zoneForm); }
  function onDeliverySubmit(e: FormEvent) { e.preventDefault(); if (deliveryForm) createDeliveryMut.mutate(deliveryForm); }
  function startEditZone(z: DeliveryZone) {
    setZoneForm({
      id: z.id, name: z.name, fee: String(z.fee), min_order: String(z.min_order),
      estimated_minutes: String(z.estimated_minutes), is_active: z.is_active,
    });
  }

  const drivers = driversQ.data ?? [];

  return (
    <div>
      <PageTitle>Livraison</PageTitle>
      {error && <p className="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">{error}</p>}

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Label>Filtrer par statut</Label>
        <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value as DeliveryStatus | '')}>
          <option value="">Tous les statuts</option>
          {ALL_DELIVERY_STATUSES.map((s) => (
            <option key={s} value={s}>{DELIVERY_STATUS_LABELS[s]}</option>
          ))}
        </Select>
        <Button variant="secondary" onClick={() => deliveriesQ.refetch()}>Actualiser</Button>
        {!deliveryForm && (
          <Button onClick={() => setDeliveryForm({ ...EMPTY_DELIVERY })}>Nouvelle livraison</Button>
        )}
      </div>

      {deliveryForm && (
        <Card className="mb-4">
          <h2 className="mb-3 text-lg font-bold">Nouvelle livraison</h2>
          <form onSubmit={onDeliverySubmit} className="grid gap-3 md:grid-cols-3">
            <div><Label>N° de commande (identifiant) *</Label>
              <Input type="number" min="1" step="1" required value={deliveryForm.order_id}
                     onChange={(e) => setDeliveryForm({ ...deliveryForm, order_id: e.target.value })} /></div>
            <div><Label>Zone de livraison</Label>
              <Select className="w-full" value={deliveryForm.zone_id}
                      onChange={(e) => setDeliveryForm({ ...deliveryForm, zone_id: e.target.value })}>
                <option value="">Sans zone</option>
                {(zonesQ.data ?? []).filter((z) => z.is_active).map((z) => (
                  <option key={z.id} value={z.id}>{z.name} — {formatMAD(z.fee)}</option>
                ))}
              </Select></div>
            <div><Label>Client (optionnel)</Label>
              <Select className="w-full" value={deliveryForm.customer_id}
                      onChange={(e) => setDeliveryForm({ ...deliveryForm, customer_id: e.target.value })}>
                <option value="">Aucun client lié</option>
                {(customersQ.data ?? []).map((c) => (
                  <option key={c.id} value={c.id}>{c.name}{c.phone ? ` — ${c.phone}` : ''}</option>
                ))}
              </Select></div>
            <div className="md:col-span-2"><Label>Adresse de livraison</Label>
              <Input value={deliveryForm.address}
                     onChange={(e) => setDeliveryForm({ ...deliveryForm, address: e.target.value })} /></div>
            <div><Label>Téléphone</Label>
              <Input value={deliveryForm.phone}
                     onChange={(e) => setDeliveryForm({ ...deliveryForm, phone: e.target.value })} /></div>
            <div><Label>Livreur (optionnel)</Label>
              <Select className="w-full" value={deliveryForm.driver_id}
                      onChange={(e) => setDeliveryForm({ ...deliveryForm, driver_id: e.target.value })}>
                <option value="">À assigner plus tard</option>
                {drivers.map((d) => (
                  <option key={d.id} value={d.id}>{d.full_name || d.username}</option>
                ))}
              </Select>
              {driversQ.isError && <p className="mt-1 text-xs text-red-700 dark:text-red-400">Liste des livreurs indisponible.</p>}
            </div>
            <div><Label>Notes</Label>
              <Input value={deliveryForm.notes}
                     onChange={(e) => setDeliveryForm({ ...deliveryForm, notes: e.target.value })} /></div>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={deliveryForm.payment_on_delivery}
                     onChange={(e) => setDeliveryForm({ ...deliveryForm, payment_on_delivery: e.target.checked })} />
              Paiement à la livraison
            </label>
            <div className="flex gap-2">
              <Button type="submit" disabled={createDeliveryMut.isPending || !(Number(deliveryForm.order_id) > 0)}>
                {createDeliveryMut.isPending ? 'Création…' : 'Créer la livraison'}
              </Button>
              <Button type="button" variant="secondary" onClick={() => setDeliveryForm(null)}>Annuler</Button>
            </div>
          </form>
        </Card>
      )}

      {deliveriesQ.isPending && <Spinner />}
      {deliveriesQ.isError && <ErrorState error={deliveriesQ.error} onRetry={() => deliveriesQ.refetch()} />}
      {deliveriesQ.data && deliveriesQ.data.length === 0 && (
        <EmptyState text="Aucune livraison pour ce filtre." />
      )}
      {deliveriesQ.data && deliveriesQ.data.length > 0 && (
        <Card className="mb-6 overflow-x-auto p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-stone-200 text-left dark:border-stone-800">
                <th className="p-3">Commande</th><th className="p-3">Client / adresse</th><th className="p-3">Zone</th>
                <th className="p-3">Livreur</th><th className="p-3">Frais</th><th className="p-3">Statut</th>
                <th className="p-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {deliveriesQ.data.map((d) => {
                const next = (DELIVERY_NEXT_STATUSES[d.status] ?? []) as DeliveryStatus[];
                const canAssign = d.status === 'PENDING' || d.status === 'ASSIGNED';
                const chosenDriver = assignDriver[d.id] ?? (d.driver_id !== null ? String(d.driver_id) : '');
                return (
                  <tr key={d.id} className="border-b border-stone-100 align-top last:border-0 dark:border-stone-800">
                    <td className="p-3 font-medium">{d.order_number ?? `Commande n°${d.order_id}`}
                      <span className="block text-xs font-normal text-stone-500 dark:text-stone-400">
                        {formatMAD(d.order_total)}
                        {d.payment_status ? ` · ${paymentStatusLabel(d.payment_status)}` : ''}
                        {d.payment_on_delivery ? ' · paiement à la livraison' : ''}
                      </span>
                      <span className="block text-xs font-normal text-stone-500 dark:text-stone-400">
                        Créée le {formatDateTime(d.created_at)}
                        {d.delivered_at ? ` · livrée le ${formatDateTime(d.delivered_at)}` : ''}
                      </span></td>
                    <td className="p-3">{d.customer_name ?? '—'}
                      <span className="block text-xs text-stone-500 dark:text-stone-400">
                        {[d.address, d.phone].filter(Boolean).join(' · ') || '—'}
                      </span>
                      {d.notes && <span className="block text-xs text-stone-500 dark:text-stone-400">{d.notes}</span>}</td>
                    <td className="p-3">{d.zone_name ?? '—'}</td>
                    <td className="p-3">{d.driver_name ?? 'Non assigné'}</td>
                    <td className="p-3">{formatMAD(d.fee)}</td>
                    <td className="p-3"><Badge tone={TONE[d.status]}>{DELIVERY_STATUS_LABELS[d.status] ?? d.status}</Badge></td>
                    <td className="p-3">
                      <div className="flex flex-wrap items-center gap-1">
                        {canAssign && (
                          <>
                            <Select aria-label="Choisir un livreur" value={chosenDriver}
                                    onChange={(e) => setAssignDriver({ ...assignDriver, [d.id]: e.target.value })}
                                    className="px-2 py-1 text-xs">
                              <option value="">Choisir un livreur…</option>
                              {drivers.map((dr) => (
                                <option key={dr.id} value={dr.id}>{dr.full_name || dr.username}</option>
                              ))}
                            </Select>
                            <Button variant="secondary" className="px-2 py-1 text-xs"
                                    disabled={assignMut.isPending || chosenDriver === ''}
                                    onClick={() => assignMut.mutate({ delivery: d, driverId: Number(chosenDriver) })}>
                              Assigner
                            </Button>
                          </>
                        )}
                        {next.map((s) => (
                          <Button key={s}
                                  variant={s === 'CANCELLED' || s === 'FAILED' ? 'danger' : 'primary'}
                                  className="px-2 py-1 text-xs"
                                  disabled={transitionMut.isPending}
                                  onClick={() => transitionMut.mutate({ delivery: d, to: s })}>
                            {DELIVERY_TRANSITION_LABELS[s] ?? DELIVERY_STATUS_LABELS[s]}
                          </Button>
                        ))}
                        {next.length === 0 && !canAssign && <span className="text-xs text-stone-500">—</span>}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Card>
      )}

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-bold">Zones de livraison</h2>
        {canManageZones && !zoneForm && (
          <Button variant="secondary" onClick={() => setZoneForm({ ...EMPTY_ZONE })}>Nouvelle zone</Button>
        )}
      </div>

      {zoneForm && canManageZones && (
        <Card className="mb-4">
          <h3 className="mb-3 font-bold">{zoneForm.id === null ? 'Nouvelle zone' : 'Modifier la zone'}</h3>
          <form onSubmit={onZoneSubmit} className="grid gap-3 md:grid-cols-4">
            <div><Label>Nom *</Label>
              <Input required value={zoneForm.name} onChange={(e) => setZoneForm({ ...zoneForm, name: e.target.value })} /></div>
            <div><Label>Frais de livraison (MAD) *</Label>
              <Input type="number" min="0" step="0.01" required value={zoneForm.fee}
                     onChange={(e) => setZoneForm({ ...zoneForm, fee: e.target.value })} /></div>
            <div><Label>Commande minimum (MAD)</Label>
              <Input type="number" min="0" step="0.01" value={zoneForm.min_order}
                     onChange={(e) => setZoneForm({ ...zoneForm, min_order: e.target.value })} /></div>
            <div><Label>Délai estimé (minutes) *</Label>
              <Input type="number" min="1" step="1" required value={zoneForm.estimated_minutes}
                     onChange={(e) => setZoneForm({ ...zoneForm, estimated_minutes: e.target.value })} /></div>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={zoneForm.is_active}
                     onChange={(e) => setZoneForm({ ...zoneForm, is_active: e.target.checked })} />
              Zone active
            </label>
            <div className="flex gap-2">
              <Button type="submit"
                      disabled={saveZoneMut.isPending || zoneForm.name.trim() === '' || zoneForm.fee === '' || !(Number(zoneForm.estimated_minutes) > 0)}>
                {saveZoneMut.isPending ? 'Enregistrement…' : 'Enregistrer'}
              </Button>
              <Button type="button" variant="secondary" onClick={() => setZoneForm(null)}>Annuler</Button>
            </div>
          </form>
        </Card>
      )}

      {confirmDeleteZone && canManageZones && (
        <Card className="mb-4 border-red-300 dark:border-red-900">
          <p className="text-sm">Supprimer la zone <strong>{confirmDeleteZone.name}</strong> ?</p>
          <div className="mt-3 flex gap-2">
            <Button variant="danger" disabled={deleteZoneMut.isPending}
                    onClick={() => deleteZoneMut.mutate(confirmDeleteZone)}>
              Confirmer la suppression
            </Button>
            <Button variant="secondary" onClick={() => setConfirmDeleteZone(null)}>Retour</Button>
          </div>
        </Card>
      )}

      {zonesQ.isPending && <Spinner />}
      {zonesQ.isError && <ErrorState error={zonesQ.error} onRetry={() => zonesQ.refetch()} />}
      {zonesQ.data && zonesQ.data.length === 0 && <EmptyState text="Aucune zone de livraison définie." />}
      {zonesQ.data && zonesQ.data.length > 0 && (
        <Card className="overflow-x-auto p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-stone-200 text-left dark:border-stone-800">
                <th className="p-3">Zone</th><th className="p-3">Frais</th><th className="p-3">Minimum</th>
                <th className="p-3">Délai estimé</th><th className="p-3">État</th>
                {canManageZones && <th className="p-3">Actions</th>}
              </tr>
            </thead>
            <tbody>
              {zonesQ.data.map((z) => (
                <tr key={z.id} className="border-b border-stone-100 last:border-0 dark:border-stone-800">
                  <td className="p-3 font-medium">{z.name}</td>
                  <td className="p-3">{formatMAD(z.fee)}</td>
                  <td className="p-3">{formatMAD(z.min_order)}</td>
                  <td className="p-3">{z.estimated_minutes} min</td>
                  <td className="p-3">
                    <Badge tone={z.is_active ? 'green' : 'stone'}>{z.is_active ? 'Active' : 'Inactive'}</Badge>
                  </td>
                  {canManageZones && (
                    <td className="p-3">
                      <div className="flex flex-wrap gap-1">
                        <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => startEditZone(z)}>Modifier</Button>
                        <Button variant="danger" className="px-2 py-1 text-xs" onClick={() => setConfirmDeleteZone(z)}>Supprimer</Button>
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
