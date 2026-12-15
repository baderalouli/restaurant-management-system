import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type { Recipe } from '../api/types';
import { formatMAD } from '../lib/format';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, PageTitle, Select, Spinner } from '../components/ui';
import { useAuth } from '../stores/auth';

interface DraftLine { ingredient_id: number; quantity: string; waste_percent: string }

export default function Recipes() {
  const qc = useQueryClient();
  const canManage = useAuth((s) => s.hasPermission)('recipes.manage');
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<Recipe | null>(null);
  const [lines, setLines] = useState<DraftLine[]>([]);

  const recipesQ = useQuery({ queryKey: ['recipes'], queryFn: api.recipes });
  const ingredientsQ = useQuery({ queryKey: ['ingredients', false], queryFn: () => api.ingredients(false) });

  const saveMut = useMutation({
    mutationFn: () => api.setRecipe(editing!.product_id, lines.map((l) => ({
      ingredient_id: l.ingredient_id, quantity: Number(l.quantity),
      waste_percent: Number(l.waste_percent || 0),
    }))),
    onSuccess: () => { setEditing(null); setError(null); qc.invalidateQueries({ queryKey: ['recipes'] }); },
    onError: (e) => setError(e instanceof Error ? e.message : 'Enregistrement impossible.'),
  });

  function startEdit(r: Recipe) {
    setEditing(r);
    setLines(r.items.map((i) => ({
      ingredient_id: i.ingredient_id, quantity: i.quantity, waste_percent: i.waste_percent,
    })));
  }

  return (
    <div>
      <PageTitle>Recettes / Fiches techniques</PageTitle>
      <p className="mb-4 text-sm text-stone-500 dark:text-stone-400">
        Le coût matière et la marge sont calculés par le serveur (Decimal, perte incluse).
        À la fin d'une commande, les ingrédients sont déduits automatiquement du stock.
      </p>
      {error && <p className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">{error}</p>}
      {recipesQ.isPending && <Spinner />}
      {recipesQ.isError && <ErrorState error={recipesQ.error} onRetry={() => recipesQ.refetch()} />}
      {recipesQ.data && recipesQ.data.length === 0 && <EmptyState text="Aucun produit." />}
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {(recipesQ.data ?? []).map((r) => (
          <Card key={r.product_id}>
            <div className="flex items-start justify-between gap-2">
              <h3 className="font-semibold">{r.product_name}</h3>
              {r.items.length === 0 ? <Badge tone="amber">Sans recette</Badge> : <Badge tone="green">{r.items.length} ingrédient(s)</Badge>}
            </div>
            <dl className="mt-2 space-y-1 text-sm">
              <div className="flex justify-between"><dt>Prix de vente</dt><dd>{formatMAD(r.price)}</dd></div>
              <div className="flex justify-between"><dt>Coût matière</dt><dd className="font-bold">{formatMAD(r.recipe_cost)}</dd></div>
              <div className="flex justify-between"><dt>Marge</dt><dd>{formatMAD(r.margin)} ({r.margin_percent} %)</dd></div>
            </dl>
            {r.items.length > 0 && (
              <ul className="mt-2 space-y-1 border-t border-stone-100 pt-2 text-sm dark:border-stone-800">
                {r.items.map((i) => (
                  <li key={i.id} className="flex justify-between">
                    <span>{i.ingredient_name} — {i.effective_quantity} {i.unit}</span>
                    <span>{formatMAD(i.line_cost)}</span>
                  </li>
                ))}
              </ul>
            )}
            {canManage && <Button variant="secondary" className="mt-3" onClick={() => startEdit(r)}>Modifier la recette</Button>}
          </Card>
        ))}
      </div>

      {editing && (
        <Card className="mt-4">
          <h2 className="mb-3 font-semibold">Recette — {editing.product_name}</h2>
          <div className="space-y-2">
            {lines.map((line, idx) => (
              <div key={idx} className="grid gap-2 sm:grid-cols-[1fr_140px_140px_auto]">
                <div>{idx === 0 && <Label>Ingrédient</Label>}
                  <Select value={line.ingredient_id} className="w-full"
                    onChange={(e) => setLines(lines.map((l, i) => i === idx ? { ...l, ingredient_id: Number(e.target.value) } : l))}>
                    {(ingredientsQ.data ?? []).map((ing) => (
                      <option key={ing.id} value={ing.id}>{ing.name} ({ing.unit})</option>
                    ))}
                  </Select></div>
                <div>{idx === 0 && <Label>Quantité / portion</Label>}
                  <Input type="number" min="0" step="0.001" value={line.quantity}
                    onChange={(e) => setLines(lines.map((l, i) => i === idx ? { ...l, quantity: e.target.value } : l))} /></div>
                <div>{idx === 0 && <Label>Perte (%)</Label>}
                  <Input type="number" min="0" max="100" step="0.5" value={line.waste_percent}
                    onChange={(e) => setLines(lines.map((l, i) => i === idx ? { ...l, waste_percent: e.target.value } : l))} /></div>
                <div className={idx === 0 ? 'pt-6' : ''}>
                  <Button variant="danger" onClick={() => setLines(lines.filter((_, i) => i !== idx))}>Retirer</Button>
                </div>
              </div>
            ))}
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button variant="secondary" disabled={!ingredientsQ.data?.length}
              onClick={() => setLines([...lines, { ingredient_id: ingredientsQ.data![0].id, quantity: '', waste_percent: '0' }])}>
              + Ajouter un ingrédient
            </Button>
            <Button disabled={saveMut.isPending || lines.some((l) => !l.quantity)} onClick={() => saveMut.mutate()}>
              Enregistrer la recette
            </Button>
            <Button variant="secondary" onClick={() => setEditing(null)}>Annuler</Button>
          </div>
        </Card>
      )}
    </div>
  );
}
