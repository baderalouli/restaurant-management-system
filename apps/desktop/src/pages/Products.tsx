import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import type { Product } from '../api/types';
import { useAuth } from '../stores/auth';
import { formatMAD } from '../lib/format';
import { Badge, Button, Card, EmptyState, ErrorState, Input, Label, PageTitle, Select, Spinner } from '../components/ui';
import { categoryFallback, productImageUrl } from '../lib/productImage';

interface FormState {
  id: number | null;
  name: string;
  category_id: string;
  price: string;
  tax_rate: string;
  description: string;
  image_url: string;
  is_available: boolean;
}
const EMPTY: FormState = { id: null, name: '', category_id: '', price: '', tax_rate: '10', description: '', image_url: '', is_available: true };

export default function Products() {
  const queryClient = useQueryClient();
  const canManage = useAuth((s) => s.hasPermission)('products.manage');
  const [search, setSearch] = useState('');
  const [form, setForm] = useState<FormState | null>(null);
  const [newCategory, setNewCategory] = useState('');
  const [confirmDelete, setConfirmDelete] = useState<Product | null>(null);
  const [error, setError] = useState<string | null>(null);

  const categoriesQ = useQuery({ queryKey: ['categories'], queryFn: api.categories });
  const productsQ = useQuery({ queryKey: ['products', search], queryFn: () => api.products(search || undefined) });
  const categoryName = (id: number | null) => categoriesQ.data?.find((c) => c.id === id)?.name ?? '—';

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['products'] });
    queryClient.invalidateQueries({ queryKey: ['categories'] });
  };
  const onError = (e: unknown) => setError(e instanceof Error ? e.message : 'Action impossible.');
  const onOk = () => { setError(null); invalidate(); };

  const saveMut = useMutation({
    mutationFn: (f: FormState) => {
      const payload = {
        name: f.name.trim(),
        category_id: f.category_id === '' ? null : Number(f.category_id),
        price: f.price,
        tax_rate: Number(f.tax_rate),
        description: f.description.trim() || null,
        image_url: f.image_url.trim() || null,
        is_available: f.is_available,
      };
      return f.id === null ? api.createProduct(payload) : api.updateProduct(f.id, payload);
    },
    onSuccess: () => { setForm(null); onOk(); },
    onError,
  });
  const toggleMut = useMutation({
    mutationFn: (p: Product) =>
      api.updateProduct(p.id, {
        name: p.name, category_id: p.category_id, price: p.price,
        tax_rate: p.tax_rate, description: p.description, image_url: p.image_url ?? null,
        is_available: !p.is_available,
      }),
    onSuccess: onOk,
    onError,
  });
  const deleteMut = useMutation({
    mutationFn: (p: Product) => api.deleteProduct(p.id),
    onSuccess: () => { setConfirmDelete(null); onOk(); },
    onError,
  });
  const categoryMut = useMutation({
    mutationFn: () => api.createCategory(newCategory.trim()),
    onSuccess: () => { setNewCategory(''); onOk(); },
    onError,
  });

  function edit(p: Product) {
    setForm({
      id: p.id, name: p.name, category_id: p.category_id === null ? '' : String(p.category_id),
      price: String(p.price), tax_rate: String(p.tax_rate), description: p.description ?? '',
      image_url: p.image_url ?? '',
      is_available: p.is_available,
    });
  }
  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (form) saveMut.mutate(form);
  }

  return (
    <div>
      <PageTitle>Produits</PageTitle>
      {!canManage && (
        <p className="mb-4 rounded-xl bg-amber-50 p-3 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-200">
          Lecture seule : la permission <strong>products.manage</strong> est requise pour créer, modifier ou supprimer des produits.
        </p>
      )}
      {error && <p className="mb-4 rounded-xl bg-red-50 p-3 text-sm text-red-800 dark:bg-red-950 dark:text-red-200" role="alert">{error}</p>}

      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Input placeholder="Rechercher un produit…" value={search} onChange={(e) => setSearch(e.target.value)} className="max-w-xs" />
        {canManage && <Button onClick={() => setForm(EMPTY)}>Nouveau produit</Button>}
      </div>

      {canManage && (
        <Card className="mb-4">
          <h2 className="mb-2 text-sm font-semibold">Nouvelle catégorie</h2>
          <div className="flex gap-2">
            <Input value={newCategory} onChange={(e) => setNewCategory(e.target.value)} placeholder="Ex. Plats principaux" className="max-w-xs" />
            <Button variant="secondary" disabled={categoryMut.isPending || newCategory.trim() === ''} onClick={() => categoryMut.mutate()}>
              Ajouter la catégorie
            </Button>
          </div>
        </Card>
      )}

      {form && canManage && (
        <Card className="mb-4">
          <h2 className="mb-3 font-semibold">{form.id === null ? 'Nouveau produit' : 'Modifier le produit'}</h2>
          <form onSubmit={onSubmit} className="grid gap-3 md:grid-cols-2">
            <div>
              <Label>Nom</Label>
              <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
            </div>
            <div>
              <Label>Catégorie</Label>
              <Select value={form.category_id} onChange={(e) => setForm({ ...form, category_id: e.target.value })} className="w-full">
                <option value="">Sans catégorie</option>
                {(categoriesQ.data ?? []).map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </Select>
            </div>
            <div>
              <Label>Prix (MAD)</Label>
              <Input type="number" min="0" step="0.01" value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value })} required />
            </div>
            <div>
              <Label>Taux de taxe (%)</Label>
              <Input type="number" min="0" step="0.01" value={form.tax_rate} onChange={(e) => setForm({ ...form, tax_rate: e.target.value })} required />
            </div>
            <div className="md:col-span-2">
              <Label>Description</Label>
              <Input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
            </div>
            <div className="md:col-span-2">
              <Label>Image (chemin local ou URL, optionnel)</Label>
              <div className="flex items-center gap-3">
                <img
                  src={productImageUrl(form.image_url || null, categoryName(form.category_id === '' ? null : Number(form.category_id)))}
                  onError={(e) => { e.currentTarget.src = categoryFallback(categoryName(form.category_id === '' ? null : Number(form.category_id))); }}
                  alt=""
                  className="h-14 w-14 shrink-0 rounded-xl object-cover shadow-soft"
                />
                <Input
                  value={form.image_url}
                  onChange={(e) => setForm({ ...form, image_url: e.target.value })}
                  placeholder="/products/tajine-poulet.svg"
                />
              </div>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                Vide = illustration par défaut de la catégorie.
              </p>
            </div>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={form.is_available} onChange={(e) => setForm({ ...form, is_available: e.target.checked })} />
              Disponible à la vente
            </label>
            <div className="flex gap-2 md:col-span-2">
              <Button type="submit" disabled={saveMut.isPending}>{saveMut.isPending ? 'Enregistrement…' : 'Enregistrer'}</Button>
              <Button type="button" variant="secondary" onClick={() => setForm(null)}>Annuler</Button>
            </div>
          </form>
        </Card>
      )}

      {confirmDelete && (
        <Card className="mb-4 border-red-300 dark:border-red-900">
          <p className="text-sm">Supprimer (désactiver) le produit <strong>{confirmDelete.name}</strong> ?</p>
          <div className="mt-3 flex gap-2">
            <Button variant="danger" disabled={deleteMut.isPending} onClick={() => deleteMut.mutate(confirmDelete)}>Confirmer la suppression</Button>
            <Button variant="secondary" onClick={() => setConfirmDelete(null)}>Retour</Button>
          </div>
        </Card>
      )}

      {productsQ.isPending && <Spinner />}
      {productsQ.isError && <ErrorState error={productsQ.error} onRetry={() => productsQ.refetch()} />}
      {productsQ.data && productsQ.data.length === 0 && <EmptyState text="Aucun produit." />}
      {productsQ.data && productsQ.data.length > 0 && (
        <Card className="overflow-x-auto p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-left dark:border-slate-800">
                <th className="p-3">Image</th><th className="p-3">Nom</th><th className="p-3">Catégorie</th><th className="p-3">Prix</th>
                <th className="p-3">Taxe</th><th className="p-3">Disponibilité</th>
                {canManage && <th className="p-3">Actions</th>}
              </tr>
            </thead>
            <tbody>
              {productsQ.data.map((p) => (
                <tr key={p.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800">
                  <td className="p-3">
                    <img
                      src={productImageUrl(p.image_url, categoryName(p.category_id))}
                      onError={(e) => { e.currentTarget.src = categoryFallback(categoryName(p.category_id)); }}
                      alt={p.name}
                      loading="eager"
                      className="h-12 w-12 rounded-xl object-cover shadow-soft"
                    />
                  </td>
                  <td className="p-3 font-medium">{p.name}</td>
                  <td className="p-3">{categoryName(p.category_id)}</td>
                  <td className="p-3">{formatMAD(p.price)}</td>
                  <td className="p-3">{p.tax_rate} %</td>
                  <td className="p-3">
                    {p.is_available ? <Badge tone="green">Disponible</Badge> : <Badge tone="red">Indisponible</Badge>}
                  </td>
                  {canManage && (
                    <td className="p-3">
                      <div className="flex flex-wrap gap-1">
                        <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => edit(p)}>Modifier</Button>
                        <Button variant="secondary" className="px-2 py-1 text-xs" disabled={toggleMut.isPending} onClick={() => toggleMut.mutate(p)}>
                          {p.is_available ? 'Rendre indisponible' : 'Rendre disponible'}
                        </Button>
                        <Button variant="danger" className="px-2 py-1 text-xs" onClick={() => setConfirmDelete(p)}>Supprimer</Button>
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
