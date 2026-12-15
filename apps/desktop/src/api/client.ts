import type {
  AuditEntry, Category, CreateOrderPayload, DashboardSummary, LoginResponse,
  Order, OrderStatus, PaymentMethod, Product, Receipt, User,
  DiningArea, RestaurantTable, TableStatus, Reservation, StaffMember,
  Ingredient, StockMovement, Recipe, Supplier, PurchaseOrder,
  QrSettings, QrTableStatus, PublicMenu, PublicOrderResult, StaffNotification,
} from './types';

export const API_URL = (import.meta.env.VITE_API_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '');
export const TOKEN_KEY = 'rms_token';

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

let onUnauthorized: (() => void) | null = null;
/** Enregistré par le store d'auth : 401 => déconnexion + redirection login. */
export function setUnauthorizedHandler(fn: (() => void) | null) {
  onUnauthorized = fn;
}

function parseDetail(body: unknown, status: number): string {
  if (body && typeof body === 'object' && 'detail' in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === 'string') return d;
    if (Array.isArray(d)) {
      // Erreurs de validation FastAPI : [{loc, msg, ...}]
      return d.map((e) => (e && typeof e === 'object' && 'msg' in e ? String((e as { msg: unknown }).msg) : JSON.stringify(e))).join(' ; ');
    }
  }
  return `Erreur ${status} du serveur.`;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = localStorage.getItem(TOKEN_KEY);
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...init.headers,
      },
    });
  } catch {
    throw new ApiError(0, `Serveur injoignable (${API_URL}). Vérifiez que le backend est démarré.`);
  }
  if (res.status === 401) {
    const body = await res.json().catch(() => null);
    onUnauthorized?.();
    throw new ApiError(401, parseDetail(body, 401) || 'Session expirée, veuillez vous reconnecter.');
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(res.status, parseDetail(body, res.status));
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const qs = (params: Record<string, string | number | undefined>) => {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== '') p.set(k, String(v));
  });
  const s = p.toString();
  return s ? `?${s}` : '';
};

export const api = {
  login: (username: string, password: string) =>
    request<LoginResponse>('/api/auth/login', { method: 'POST', body: JSON.stringify({ username, password }) }),
  me: () => request<User>('/api/auth/me'),
  logout: () => request<void>('/api/auth/logout', { method: 'POST' }),
  changePassword: (current_password: string, new_password: string) =>
    request<unknown>('/api/auth/change-password', { method: 'POST', body: JSON.stringify({ current_password, new_password }) }),

  categories: () => request<Category[]>('/api/categories'),
  createCategory: (name: string) =>
    request<Category>('/api/categories', { method: 'POST', body: JSON.stringify({ name }) }),

  products: (search?: string, category_id?: number) =>
    request<Product[]>(`/api/products${qs({ search, category_id })}`),
  createProduct: (payload: Partial<Product>) =>
    request<Product>('/api/products', { method: 'POST', body: JSON.stringify(payload) }),
  updateProduct: (id: number, payload: Partial<Product>) =>
    request<Product>(`/api/products/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteProduct: (id: number) =>
    request<void>(`/api/products/${id}`, { method: 'DELETE' }),

  orders: (status?: OrderStatus) => request<Order[]>(`/api/orders${qs({ status })}`),
  order: (id: number) => request<Order>(`/api/orders/${id}`),
  createOrder: (payload: CreateOrderPayload) =>
    request<Order>('/api/orders', { method: 'POST', body: JSON.stringify(payload) }),
  transition: (id: number, to_status: OrderStatus, reason?: string, stockOverride?: boolean) =>
    request<Order>(`/api/orders/${id}/transition`, { method: 'POST', body: JSON.stringify({ to_status, ...(reason ? { reason } : {}), ...(stockOverride ? { stock_override: true } : {}) }) }),
  addPayment: (id: number, method: PaymentMethod, amount: number) =>
    request<Order>(`/api/orders/${id}/payments`, { method: 'POST', body: JSON.stringify({ method, amount }) }),
  receipt: (id: number) => request<Receipt>(`/api/orders/${id}/receipt`),

  staff: () => request<StaffMember[]>('/api/staff'),
  areas: () => request<DiningArea[]>('/api/areas'),
  createArea: (name: string) =>
    request<DiningArea>('/api/areas', { method: 'POST', body: JSON.stringify({ name }) }),
  deleteArea: (id: number) => request<{ ok: boolean }>(`/api/areas/${id}`, { method: 'DELETE' }),
  tables: () => request<RestaurantTable[]>('/api/tables'),
  createTable: (payload: { area_id: number; name: string; capacity: number; waiter_id?: number }) =>
    request<RestaurantTable>('/api/tables', { method: 'POST', body: JSON.stringify(payload) }),
  updateTable: (id: number, payload: Partial<RestaurantTable>) =>
    request<RestaurantTable>(`/api/tables/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  setTableStatus: (id: number, status: TableStatus) =>
    request<RestaurantTable>(`/api/tables/${id}/status`, { method: 'POST', body: JSON.stringify({ status }) }),
  deleteTable: (id: number) => request<{ ok: boolean }>(`/api/tables/${id}`, { method: 'DELETE' }),
  reservations: () => request<Reservation[]>('/api/reservations'),
  createReservation: (payload: Record<string, unknown>) =>
    request<Reservation>('/api/reservations', { method: 'POST', body: JSON.stringify(payload) }),
  reservationTransition: (id: number, status: string) =>
    request<Reservation>(`/api/reservations/${id}/transition`, { method: 'POST', body: JSON.stringify({ status }) }),

  ingredients: (lowStock?: boolean) =>
    request<Ingredient[]>(`/api/inventory/ingredients${lowStock ? '?low_stock=true' : ''}`),
  createIngredient: (payload: Record<string, unknown>) =>
    request<Ingredient>('/api/inventory/ingredients', { method: 'POST', body: JSON.stringify(payload) }),
  updateIngredient: (id: number, payload: Record<string, unknown>) =>
    request<Ingredient>(`/api/inventory/ingredients/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteIngredient: (id: number) =>
    request<{ ok: boolean }>(`/api/inventory/ingredients/${id}`, { method: 'DELETE' }),
  createMovement: (ingredientId: number, payload: Record<string, unknown>) =>
    request<StockMovement>(`/api/inventory/ingredients/${ingredientId}/movements`, { method: 'POST', body: JSON.stringify(payload) }),
  movements: () => request<StockMovement[]>('/api/inventory/movements?limit=50'),
  stockAlerts: () => request<{ count: number; items: Ingredient[] }>('/api/inventory/alerts'),
  valuation: () => request<{ total_value: string; currency: string; items: Ingredient[] }>('/api/inventory/valuation'),
  recipes: () => request<Recipe[]>('/api/recipes'),
  setRecipe: (productId: number, items: { ingredient_id: number; quantity: number; waste_percent: number }[]) =>
    request<Recipe>(`/api/recipes/${productId}`, { method: 'PUT', body: JSON.stringify({ items }) }),
  suppliers: () => request<Supplier[]>('/api/suppliers'),
  createSupplier: (payload: Record<string, unknown>) =>
    request<Supplier>('/api/suppliers', { method: 'POST', body: JSON.stringify(payload) }),
  deleteSupplier: (id: number) =>
    request<{ ok: boolean }>(`/api/suppliers/${id}`, { method: 'DELETE' }),
  purchases: () => request<PurchaseOrder[]>('/api/purchases'),
  createPurchase: (payload: Record<string, unknown>) =>
    request<PurchaseOrder>('/api/purchases', { method: 'POST', body: JSON.stringify(payload) }),
  purchaseAction: (id: number, action: 'send' | 'cancel') =>
    request<PurchaseOrder>(`/api/purchases/${id}/${action}`, { method: 'POST' }),
  receivePurchase: (id: number, items: { item_id: number; quantity: number }[]) =>
    request<PurchaseOrder>(`/api/purchases/${id}/receive`, { method: 'POST', body: JSON.stringify({ items }) }),

  qrSettings: () => request<QrSettings>('/api/qr/settings'),
  updateQrSettings: (payload: Partial<QrSettings>) =>
    request<QrSettings>('/api/qr/settings', { method: 'PUT', body: JSON.stringify(payload) }),
  qrTables: () => request<{ tables: QrTableStatus[]; takeaway: Record<string, unknown>; settings: QrSettings }>('/api/qr/tables'),
  regenerateQr: (tableId: number) =>
    request<{ table_id: number; table_name: string; token: string; menu_url: string }>(
      `/api/qr/tables/${tableId}/regenerate`, { method: 'POST', body: JSON.stringify({}) }),
  deactivateQr: (tableId: number) =>
    request<{ ok: boolean }>(`/api/qr/tables/${tableId}/deactivate`, { method: 'POST' }),
  regenerateTakeawayQr: () =>
    request<{ kind: string; token: string; menu_url: string }>(
      '/api/qr/takeaway/regenerate', { method: 'POST', body: JSON.stringify({}) }),
  deactivateTakeawayQr: () =>
    request<{ ok: boolean }>('/api/qr/takeaway/deactivate', { method: 'POST' }),
  notifications: () =>
    request<{ unread_count: number; items: StaffNotification[] }>('/api/notifications'),
  markNotificationRead: (id: number) =>
    request<{ ok: boolean }>(`/api/notifications/${id}/read`, { method: 'POST' }),
  markAllNotificationsRead: () =>
    request<{ ok: boolean }>('/api/notifications/read-all', { method: 'POST' }),

  dashboard: () => request<DashboardSummary>('/api/dashboard/summary'),
  audit: () => request<AuditEntry[]>('/api/audit'),
};

/** API publique QR : aucun jeton d'authentification n'est envoyé. */
async function publicRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { 'Content-Type': 'application/json', ...init.headers },
    });
  } catch {
    throw new ApiError(0, 'Serveur injoignable. Vérifiez votre connexion.');
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(res.status, parseDetail(body, res.status));
  }
  return (await res.json()) as T;
}

export const publicApi = {
  menu: (token: string) =>
    publicRequest<PublicMenu>(`/api/public/menu?token=${encodeURIComponent(token)}`),
  createOrder: (payload: Record<string, unknown>) =>
    publicRequest<PublicOrderResult>('/api/public/orders', {
      method: 'POST', body: JSON.stringify(payload),
    }),
  orderStatus: (trackingToken: string) =>
    publicRequest<PublicOrderResult>(`/api/public/orders/${encodeURIComponent(trackingToken)}`),
};
