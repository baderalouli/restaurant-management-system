import type {
  AuditEntry, Category, CreateOrderPayload, DashboardSummary, LoginResponse,
  Order, OrderStatus, PaymentMethod, Product, Receipt, User,
  DiningArea, RestaurantTable, TableStatus, Reservation, StaffMember,
  Ingredient, StockMovement, Recipe, Supplier, PurchaseOrder,
  QrSettings, QrTableStatus, PublicMenu, PublicOrderResult, StaffNotification,
  CashSession, CashMovementType, ZReport, Customer, CustomerDetail, CustomerPayload,
  DeliveryZone, Delivery, DeliveryStatus, DeliveryDriver,
  Employee, EmployeePayload, Shift, Attendance,
  SalesReport, TaxReport, InventoryReport,
  BackupRecord, BackupSettings, NotificationPreference,
  SetupStatus, SetupInitializePayload, RestaurantProfile,
  HardwareStatus, HardwareConfig, PrintJob, PrintTarget, BarcodeLookup,
  ReportEmailSettings, ReportEmailSendResult,
  WaiterTasks, TasksOverview,
} from './types';

/** API base URL. Explicit VITE_API_URL wins. Otherwise same-origin (''):
 * Vite proxies /api and /ws to the backend, so the LAN IP, localhost and
 * the public tunnel URL all work with a single origin — a phone scanning
 * the table QR over mobile data reaches the API through the tunnel.
 * Electron file:// has no hostname: fall back to the local backend. */
export function resolveApiUrl(envUrl: string | undefined, hostname: string | undefined): string {
  if (envUrl) return envUrl.replace(/\/$/, '');
  if (!hostname) return 'http://127.0.0.1:8000';
  return '';
}
export const API_URL = resolveApiUrl(
  import.meta.env.VITE_API_URL,
  typeof window !== 'undefined' ? window.location.hostname : undefined,
);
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

  /* ---- Tâches serveur ---- */
  tasksMe: () => request<WaiterTasks>('/api/tasks/me'),
  tasksOverview: () => request<TasksOverview>('/api/tasks'),
  claimTaskOrder: (id: number) =>
    request<Order>(`/api/tasks/orders/${id}/claim`, { method: 'POST', body: JSON.stringify({}) }),
  assignTaskOrder: (id: number, waiter_id: number) =>
    request<Order>(`/api/tasks/orders/${id}/assign`, { method: 'POST', body: JSON.stringify({ waiter_id }) }),
  confirmQrOrder: (id: number) =>
    request<Order>(`/api/tasks/orders/${id}/confirm-qr`, { method: 'POST', body: JSON.stringify({}) }),
  serveTaskOrder: (id: number) =>
    request<Order>(`/api/tasks/orders/${id}/serve`, { method: 'POST', body: JSON.stringify({}) }),
  assignTaskTable: (id: number, waiter_id: number | null) =>
    request<unknown>(`/api/tasks/tables/${id}/assign`, { method: 'POST', body: JSON.stringify({ waiter_id }) }),
  seatTaskReservation: (id: number) =>
    request<unknown>(`/api/tasks/reservations/${id}/seat`, { method: 'POST', body: JSON.stringify({}) }),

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
  notificationPreferences: () =>
    request<{ items: NotificationPreference[] }>('/api/notifications/preferences'),
  updateNotificationPreference: (type: string, enabled: boolean) =>
    request<NotificationPreference>('/api/notifications/preferences', {
      method: 'PUT', body: JSON.stringify({ type, enabled }),
    }),
  scanNotifications: () =>
    request<{ reservation_reminders_created: number; low_stock_created: number }>(
      '/api/notifications/scan', { method: 'POST' }),

  backups: () =>
    request<{ items: BackupRecord[]; settings: BackupSettings }>('/api/backups'),
  createBackup: () =>
    request<BackupRecord>('/api/backups', { method: 'POST' }),
  updateBackupSettings: (payload: Partial<BackupSettings>) =>
    request<BackupSettings>('/api/backups/settings', {
      method: 'PUT', body: JSON.stringify(payload),
    }),
  verifyBackup: (id: number) =>
    request<{ ok: boolean; backup: BackupRecord }>(`/api/backups/${id}/verify`, { method: 'POST' }),
  restoreBackup: (id: number, confirmation_text: string) =>
    request<{ ok: boolean; safeguard_filename: string }>(`/api/backups/${id}/restore`, {
      method: 'POST',
      body: JSON.stringify({ confirm: true, confirmation_text }),
    }),
  deleteBackup: (id: number) =>
    request<{ ok: boolean }>(`/api/backups/${id}`, { method: 'DELETE' }),

  refundOrder: (id: number, amount: number, method: 'CASH' | 'CARD', reason: string) =>
    request<Order>(`/api/orders/${id}/refund`, { method: 'POST', body: JSON.stringify({ amount, method, reason }) }),

  cashSessions: (status?: string) => request<CashSession[]>(`/api/cash/sessions${qs({ status })}`),
  currentCashSession: () => request<CashSession | null>('/api/cash/sessions/current'),
  openCashSession: (opening_float: number, notes?: string) =>
    request<CashSession>('/api/cash/sessions', { method: 'POST', body: JSON.stringify({ opening_float, ...(notes ? { notes } : {}) }) }),
  cashMovement: (id: number, movement_type: CashMovementType, amount: number, reason: string) =>
    request<CashSession>(`/api/cash/sessions/${id}/movements`, { method: 'POST', body: JSON.stringify({ movement_type, amount, reason }) }),
  closeCashSession: (id: number, counted_cash: number, notes?: string) =>
    request<CashSession>(`/api/cash/sessions/${id}/close`, { method: 'POST', body: JSON.stringify({ counted_cash, ...(notes ? { notes } : {}) }) }),
  zReport: (id: number) => request<ZReport>(`/api/cash/sessions/${id}/z-report`),

  customers: (search?: string) => request<Customer[]>(`/api/customers${qs({ search })}`),
  customer: (id: number) => request<CustomerDetail>(`/api/customers/${id}`),
  createCustomer: (payload: CustomerPayload) =>
    request<Customer>('/api/customers', { method: 'POST', body: JSON.stringify(payload) }),
  updateCustomer: (id: number, payload: CustomerPayload) =>
    request<Customer>(`/api/customers/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteCustomer: (id: number) => request<unknown>(`/api/customers/${id}`, { method: 'DELETE' }),
  adjustLoyalty: (id: number, points_delta: number, reason: string) =>
    request<unknown>(`/api/customers/${id}/loyalty`, { method: 'POST', body: JSON.stringify({ points_delta, reason }) }),

  deliveryZones: () => request<DeliveryZone[]>('/api/delivery/zones'),
  createDeliveryZone: (payload: { name: string; fee: number; min_order: number; estimated_minutes: number; is_active?: boolean }) =>
    request<DeliveryZone>('/api/delivery/zones', { method: 'POST', body: JSON.stringify(payload) }),
  updateDeliveryZone: (id: number, payload: { name: string; fee: number; min_order: number; estimated_minutes: number; is_active?: boolean }) =>
    request<DeliveryZone>(`/api/delivery/zones/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteDeliveryZone: (id: number) => request<unknown>(`/api/delivery/zones/${id}`, { method: 'DELETE' }),
  deliveries: (status?: DeliveryStatus) => request<Delivery[]>(`/api/delivery${qs({ status })}`),
  createDelivery: (payload: Record<string, unknown>) =>
    request<Delivery>('/api/delivery', { method: 'POST', body: JSON.stringify(payload) }),
  assignDelivery: (id: number, driver_id: number) =>
    request<Delivery>(`/api/delivery/${id}/assign`, { method: 'POST', body: JSON.stringify({ driver_id }) }),
  deliveryTransition: (id: number, to_status: DeliveryStatus) =>
    request<Delivery>(`/api/delivery/${id}/transition`, { method: 'POST', body: JSON.stringify({ to_status }) }),
  deliveryDrivers: () => request<DeliveryDriver[]>('/api/delivery/drivers'),

  employees: () => request<Employee[]>('/api/employees'),
  createEmployee: (payload: EmployeePayload) =>
    request<Employee>('/api/employees', { method: 'POST', body: JSON.stringify(payload) }),
  updateEmployee: (id: number, payload: EmployeePayload) =>
    request<Employee>(`/api/employees/${id}`, { method: 'PUT', body: JSON.stringify(payload) }),
  deleteEmployee: (id: number) => request<unknown>(`/api/employees/${id}`, { method: 'DELETE' }),
  setEmployeeRoles: (id: number, roles: string[]) =>
    request<unknown>(`/api/employees/${id}/roles`, { method: 'PUT', body: JSON.stringify({ roles }) }),
  shifts: (employee_id?: number) => request<Shift[]>(`/api/employees/shifts${qs({ employee_id })}`),
  createShift: (payload: { employee_id: number; starts_at: string; ends_at: string; role_label?: string; notes?: string }) =>
    request<Shift>('/api/employees/shifts', { method: 'POST', body: JSON.stringify(payload) }),
  cancelShift: (id: number) => request<unknown>(`/api/employees/shifts/${id}/cancel`, { method: 'POST' }),
  attendance: (employee_id?: number) => request<Attendance[]>(`/api/employees/attendance${qs({ employee_id })}`),
  clockIn: (employee_id: number) =>
    request<Attendance>('/api/employees/attendance/clock-in', { method: 'POST', body: JSON.stringify({ employee_id }) }),
  clockOut: (employee_id: number) =>
    request<Attendance>('/api/employees/attendance/clock-out', { method: 'POST', body: JSON.stringify({ employee_id }) }),

  salesReport: (date_from: string, date_to: string) =>
    request<SalesReport>(`/api/reports/sales${qs({ date_from, date_to })}`),
  taxReport: (date_from: string, date_to: string) =>
    request<TaxReport>(`/api/reports/tax${qs({ date_from, date_to })}`),
  inventoryReport: () => request<InventoryReport>('/api/reports/inventory'),

  dashboard: () => request<DashboardSummary>('/api/dashboard/summary'),
  audit: () => request<AuditEntry[]>('/api/audit'),

  /* ---- Milestone 8 ---- */
  restaurantProfile: () => request<RestaurantProfile>('/api/setup/restaurant'),
  updateRestaurantProfile: (payload: Partial<RestaurantProfile>) =>
    request<RestaurantProfile>('/api/setup/restaurant', { method: 'PUT', body: JSON.stringify(payload) }),

  hardwareStatus: () => request<HardwareStatus>('/api/hardware/status'),
  hardwareConfig: () => request<HardwareConfig>('/api/hardware/config'),
  updateHardwareConfig: (payload: HardwareConfig) =>
    request<HardwareConfig>('/api/hardware/config', { method: 'PUT', body: JSON.stringify(payload) }),
  hardwareTestPrint: (target: PrintTarget) =>
    request<PrintJob>('/api/hardware/test-print', { method: 'POST', body: JSON.stringify({ target }) }),
  printOrderReceipt: (orderId: number) =>
    request<PrintJob>(`/api/hardware/orders/${orderId}/print-receipt`, { method: 'POST', body: JSON.stringify({}) }),
  printOrderKitchen: (orderId: number) =>
    request<PrintJob>(`/api/hardware/orders/${orderId}/print-kitchen`, { method: 'POST', body: JSON.stringify({}) }),
  openCashDrawer: () =>
    request<PrintJob>('/api/hardware/cash-drawer/open', { method: 'POST', body: JSON.stringify({}) }),
  hardwareJobs: async (): Promise<PrintJob[]> => {
    const res = await request<PrintJob[] | { items: PrintJob[] }>('/api/hardware/jobs');
    return Array.isArray(res) ? res : res.items ?? [];
  },
  barcodeLookup: (code: string) =>
    request<BarcodeLookup>('/api/hardware/barcode/lookup', { method: 'POST', body: JSON.stringify({ code }) }),

  reportEmailSettings: () => request<ReportEmailSettings>('/api/reports/email-settings'),
  updateReportEmailSettings: (payload: Partial<ReportEmailSettings>) =>
    request<ReportEmailSettings>('/api/reports/email-settings', { method: 'PUT', body: JSON.stringify(payload) }),
  sendReportEmailNow: () =>
    request<ReportEmailSendResult>('/api/reports/email/send-now', { method: 'POST', body: JSON.stringify({}) }),
};

/** Télécharge un fichier binaire authentifié (rapports CSV/PDF) via blob. */
export async function downloadReport(kind: 'csv' | 'pdf', date_from: string, date_to: string): Promise<void> {
  const token = localStorage.getItem(TOKEN_KEY);
  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/reports/sales.${kind}${qs({ date_from, date_to })}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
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
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `rapport-ventes-${date_from}-${date_to}.${kind}`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/** Importe une archive de sauvegarde (vérifiée côté serveur). */
export async function importBackup(file: File): Promise<BackupRecord> {
  const token = localStorage.getItem(TOKEN_KEY);
  const form = new FormData();
  form.append('file', file);
  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/backups/import`, {
      method: 'POST', body: form,
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
  } catch {
    throw new ApiError(0, `Serveur injoignable (${API_URL}).`);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(res.status, parseDetail(body, res.status));
  }
  return (await res.json()) as BackupRecord;
}

/** Télécharge une sauvegarde authentifiée via blob. */
export async function downloadBackup(id: number, filename: string): Promise<void> {
  const token = localStorage.getItem(TOKEN_KEY);
  let res: Response;
  try {
    res = await fetch(`${API_URL}/api/backups/${id}/download`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
  } catch {
    throw new ApiError(0, `Serveur injoignable (${API_URL}).`);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(res.status, parseDetail(body, res.status));
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/**
 * API publique (QR, installation initiale) : aucun jeton n'est envoyé et un
 * 401 ne déclenche pas la déconnexion globale — indispensable avant la
 * création du premier compte administrateur.
 */
export async function publicRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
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
  setupStatus: () => publicRequest<SetupStatus>('/api/setup/status'),
  setupInitialize: (payload: SetupInitializePayload) =>
    publicRequest<Record<string, unknown>>('/api/setup/initialize', {
      method: 'POST', body: JSON.stringify(payload),
    }),
  menu: (token: string) =>
    publicRequest<PublicMenu>(`/api/public/menu?token=${encodeURIComponent(token)}`),
  createOrder: (payload: Record<string, unknown>) =>
    publicRequest<PublicOrderResult>('/api/public/orders', {
      method: 'POST', body: JSON.stringify(payload),
    }),
  orderStatus: (trackingToken: string) =>
    publicRequest<PublicOrderResult>(`/api/public/orders/${encodeURIComponent(trackingToken)}`),
};
