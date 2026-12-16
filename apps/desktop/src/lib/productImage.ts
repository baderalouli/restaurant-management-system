/**
 * Résolution des images produits.
 *
 * Le backend stocke des chemins du type `/products/tajine-poulet.svg`
 * (fichiers locaux dans `public/products/`). L'app tourne aussi en
 * Electron `file://` avec `base: './'` et un HashRouter : on réécrit donc
 * ces chemins en relatifs à la base Vite pour qu'ils marchent partout
 * (dev http, build servi, Electron). Les URL externes http(s) passent
 * telles quelles. Sans image, repli sur l'illustration de la catégorie.
 */
const BASE = import.meta.env.BASE_URL || '/';

function normalizeCategory(categoryName?: string | null): string {
  return (categoryName ?? '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '');
}

export function categoryFallback(categoryName?: string | null): string {
  const c = normalizeCategory(categoryName);
  if (c.includes('entree')) return `${BASE}products/default-entrees.svg`;
  if (c.includes('plat')) return `${BASE}products/default-plats.svg`;
  if (c.includes('dessert')) return `${BASE}products/default-desserts.svg`;
  if (c.includes('boisson')) return `${BASE}products/default-boissons.svg`;
  return `${BASE}products/default.svg`;
}

export function productImageUrl(
  imageUrl?: string | null,
  categoryName?: string | null,
): string {
  const raw = imageUrl?.trim();
  if (!raw) return categoryFallback(categoryName);
  if (/^https?:\/\//i.test(raw) || raw.startsWith('data:')) return raw;
  // Chemin local livré avec l'app : /products/x.svg ou products/x.svg
  const local = raw.replace(/^\.?\//, '');
  if (local.startsWith('products/')) return `${BASE}${local}`;
  return raw;
}
