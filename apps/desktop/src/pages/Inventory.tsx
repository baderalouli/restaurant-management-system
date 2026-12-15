import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type { Ingredient } from '../api/types';
import { formatMAD, formatDateTime } from '../lib/format';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, PageTitle, Select, Spinner } from '../components/ui';
import { useAuth } from '../stores/auth';

const UNITS = ['kg', 'g', 'L', 'ml', 'piece', 'botte', 'boite', 'sachet'];
const MOVEMENT_LABELS: Record<string, string> = {
  IN: 'Entrée', OUT: 'Sortie', ADJUSTMENT: 'Ajustement', WASTE: 'Perte / casse',
  ORDER_DEDUCTION: 'Déduction commande', PURCHASE: 'Réception achat',
};

export default function Inventory() {
  const qc = useQueryClient();
  const hasPermission = useAuth((s) => s.hasPermission);
  const canManage = hasPermission('inventory.manage');
  const canAdjust = hasPermission('inventory.adjust');
  const [onlyLow, setOnlyLow] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({ name: '', unit: 'kg', initial_stock: '', min_stock: '', unit_cost: '' });
  const [moveFor, setMoveFor] = useState<Ingredient | null>(null);
  const [move, setMove] = useState({ movement_type: 'IN', quantity: '', reason: '' });

  const ingredientsQ = useQuery({ queryKey: ['ingredients', onlyLow], queryFn: () => api.ingredients(onlyLow) });
  const alertsQ = useQuery({ queryKey: ['stock-alerts'], queryFn: api.stockAlerts });
  const valuationQ = useQuery({ queryKey: ['valuation'], queryFn: api.valuation });
  const movementsQ = useQuery({ queryKey: ['movements'], queryFn: api.movements });

  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ['ingredients'] });
    qc.invalidateQueries({ queryKey: ['stock-alerts'] });
    qc.invalidateQueries({ queryKey: ['valuation'] });
    qc.invalidateQueries({ queryKey: ['movements'] });
  };
  const onErr = (e: unknown) => setError(e instanceof Error ? e.message : 'Action impossible.');

  const createMut = useMutation({
    mutationFn: () => api.createIngredient({
      name: form.name.trim(), unit: form.unit,
      initial_stock: Number(form.initial_stock || 0),
      min_stock: Number(form.min_stock || 0),
      unit_cost: Number(form.unit_cost || 0),
    }),
    onSuccess: () => { setForm({ name: '', unit: 'kg', initial_stock: '', min_stock: '', unit_cost: '' }); setError(null); invalidate(); },
    onError: onErr,
  });
  const moveMut = useMutation({
    mutationFn: () => api.createMovement(moveFor!.id, {
      movement_type: move.movement_type, quantity: Number(move.quantity), reason: move.reason.trim(),
    }),
    onSuccess: () => { setMoveFor(null); setMove({ movement_type: 'IN', quantity: '', reason: '' }); setError(null); invalidate(); },
    onError: onErr,
  });
  const deleteMut = useMutation({
    mutationFn: (id: number) => api.deleteIngredient(id),
    onSuccess: () => { setError(null); invalidate(); },
    onError: onErr,
  });

  return (
    <div>
      <PageTitle>Stock / Inventaire</PageTitle>
      {error && <p className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">{error}</p>}
      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <Card><p className="text-sm text-stone-500">Alertes stock bas</p>
          <p className="text-2xl font-bold">{alertsQ.data?.count ?? '—'}</p></Card>
        <Card><p className="text-sm text-stone-500">Valeur du stock</p>
          <p className="text-2xl font-bold">{valuationQ.data ? formatMAD(valuationQ.data.total_value) : '—'}</p></Card>
        <Card><p className="text-sm text-stone-500">Ingrédients</p>
          <p className="text-2xl font-bold">{ingredientsQ.data?.length ?? '—'}</p></Card>
      </div>

      {canManage && (
        <Card className="mb-4">
          <h2 className="mb-3 font-semibold">Nouvel ingrédient</h2>
          <div className="grid gap-3 sm:grid-cols-5">
            <div><Label>Nom</Label><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
            <div><Label>Unité</Label>
              <Select value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })} className="w-full">
                {UNITS.map((u) => <option key={u} value={u}>{u}</option>)}
              </Select></div>
            <div><Label>Stock initial</Label><Input type="number" min="0" step="0.001" value={form.initial_stock} onChange={(e) => setForm({ ...form, initial_stock: e.target.value })} /></div>
            <div><Label>Stock minimum</Label><Input type="number" min="0" step="0.001" value={form.min_stock} onChange={(e) => setForm({ ...form, min_stock: e.target.value })} /></div>
            <div><Label>Coût unitaire (MAD)</Label><Input type="number" min="0" step="0.01" value={form.unit_cost} onChange={(e) => setForm({ ...form, unit_cost: e.target.value })} /></div>
          </div>
          <Button className="mt-3" disabled={!form.name.trim() || createMut.isPending} onClick={() => createMut.mutate()}>
            Ajouter l'ingrédient
          </Button>
        </Card>
      )}

      <div className="mb-3 flex gap-2">
        <Button variant={!onlyLow ? 'primary' : 'secondary'} onClick={() => setOnlyLow(false)}>Tous</Button>
        <Button variant={onlyLow ? 'primary' : 'secondary'} onClick={() => setOnlyLow(true)}>Stock bas uniquement</Button>
      </div>
      {ingredientsQ.isPending && <Spinner />}
      {ingredientsQ.isError && <ErrorState error={ingredientsQ.error} onRetry={() => ingredientsQ.refetch()} />}
      {ingredientsQ.data && ingredientsQ.data.length === 0 && <EmptyState text="Aucun ingrédient." />}
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {(ingredientsQ.data ?? []).map((ing) => (
          <Card key={ing.id}>
            <div className="flex items-start justify-between gap-2">
              <h3 className="font-semibold">{ing.name}</h3>
              {ing.low_stock ? <Badge tone="red">Stock bas</Badge> : <Badge tone="green">OK</Badge>}
            </div>
            <dl className="mt-2 space-y-1 text-sm">
              <div className="flex justify-between"><dt>Stock actuel</dt><dd className="font-bold">{ing.current_stock} {ing.unit}</dd></div>
              <div className="flex justify-between"><dt>Minimum</dt><dd>{ing.min_stock} {ing.unit}</dd></div>
              <div className="flex justify-between"><dt>Coût unitaire</dt><dd>{formatMAD(ing.unit_cost)} / {ing.unit}</dd></div>
              <div className="flex justify-between"><dt>Valeur</dt><dd>{formatMAD(ing.stock_value)}</dd></div>
              {ing.supplier_name && <div className="flex justify-between"><dt>Fournisseur</dt><dd>{ing.supplier_name}</dd></div>}
            </dl>
            <div className="mt-3 flex gap-2">
              {canAdjust && <Button variant="secondary" onClick={() => setMoveFor(ing)}>Mouvement</Button>}
              {canManage && <Button variant="danger" onClick={() => deleteMut.mutate(ing.id)}>Supprimer</Button>}
            </div>
          </Card>
        ))}
      </div>

      {moveFor && (
        <Card className="mt-4">
          <h2 className="mb-3 font-semibold">Mouvement de stock — {moveFor.name} ({moveFor.current_stock} {moveFor.unit})</h2>
          <div className="grid gap-3 sm:grid-cols-3">
            <div><Label>Type</Label>
              <Select value={move.movement_type} onChange={(e) => setMove({ ...move, movement_type: e.target.value })} className="w-full">
                <option value="IN">Entrée</option><option value="OUT">Sortie</option>
                <option value="WASTE">Perte / casse</option><option value="ADJUSTMENT">Ajustement (signé)</option>
              </Select></div>
            <div><Label>Quantité ({moveFor.unit})</Label>
              <Input type="number" step="0.001" value={move.quantity} onChange={(e) => setMove({ ...move, quantity: e.target.value })} /></div>
            <div><Label>Raison (obligatoire)</Label>
              <Input value={move.reason} onChange={(e) => setMove({ ...move, reason: e.target.value })} /></div>
          </div>
          <div className="mt-3 flex gap-2">
            <Button disabled={!move.quantity || !move.reason.trim() || moveMut.isPending} onClick={() => moveMut.mutate()}>Enregistrer</Button>
            <Button variant="secondary" onClick={() => setMoveFor(null)}>Annuler</Button>
          </div>
        </Card>
      )}

      <Card className="mt-4">
        <h2 className="mb-3 font-semibold">Derniers mouvements</h2>
        {movementsQ.isPending && <Spinner />}
        {movementsQ.data && movementsQ.data.length === 0 && <EmptyState text="Aucun mouvement." />}
        <ul className="space-y-1 text-sm">
          {(movementsQ.data ?? []).map((m) => (
            <li key={m.id} className="flex flex-wrap justify-between gap-2 border-b border-stone-100 py-1 dark:border-stone-800">
              <span>{m.ingredient_name} — {MOVEMENT_LABELS[m.movement_type] ?? m.movement_type}
                {m.reason ? ` (${m.reason})` : ''}</span>
              <span>{Number(m.quantity_delta) > 0 ? '+' : ''}{m.quantity_delta} {m.unit} → {m.quantity_after} {m.unit}
                <span className="ml-2 text-stone-500">{formatDateTime(m.created_at)}</span></span>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
