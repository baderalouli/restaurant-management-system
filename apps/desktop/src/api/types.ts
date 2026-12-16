export interface User {
  id: number;
  username: string;
  full_name: string;
  roles: string[];
  permissions: string[];
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Category {
  id: number;
  name: string;
}

export interface Product {
  id: number;
  name: string;
  category_id: number | null;
  /** Decimal sérialisé en chaîne par le backend. */
  price: string;
  tax_rate: string | number;
  is_available: boolean;
  description: string | null;
  barcode?: string | null;
  image_url?: string | null;
}

export type OrderType = 'DINE_IN' | 'TAKEAWAY' | 'DELIVERY';
export type OrderStatus =
  | 'DRAFT' | 'CONFIRMED' | 'SENT_TO_KITCHEN' | 'PREPARING'
  | 'READY' | 'SERVED' | 'COMPLETED' | 'CANCELLED';
export type PaymentMethod = 'CASH' | 'CARD' | 'MIXED';

export interface OrderItem {
  id?: number;
  product_id?: number;
  product_name: string;
  quantity: number;
  unit_price: string | number;
  line_total: string | number;
  note?: string | null;
}

export interface Order {
  id: number;
  order_number: string;
  status: OrderStatus;
  order_type: OrderType;
  source?: string;
  table_number?: string | null;
  table_id?: number | null;
  waiter_id?: number | null;
  customer_name?: string | null;
  subtotal: string | number;
  tax_total: string | number;
  discount_total: string | number;
  total: string | number;
  amount_paid: string | number;
  payment_status: string;
  items: OrderItem[];
  created_at: string;
}

export interface CreateOrderPayload {
  order_type: OrderType;
  source?: string;
  table_number?: string;
  table_id?: number;
  waiter_id?: number;
  customer_name?: string;
  discount_percent?: number;
  /** Clé d'idempotence : un doublon renvoie la commande d'origine. */
  idempotency_key?: string;
  items: { product_id: number; quantity: number; note?: string }[];
}

export interface LowStockAlert {
  id?: number;
  name?: string;
  ingredient_name?: string;
  current_stock?: string | number;
  min_stock?: string | number;
  unit?: string | null;
}

export interface DashboardSummary {
  today_revenue: string | number;
  today_orders: number;
  average_order_value: string | number;
  active_orders: number;
  popular_products: { name: string; quantity_sold: number }[];
  currency: string;
  revenue_last_7_days?: { day: string; revenue: string | number; orders: number }[];
  orders_by_status?: { status: string; count: number }[];
  payment_methods_today?: { method: string; count: number; amount: string | number }[];
  tables?: {
    total: number; free: number; occupied: number; reserved: number;
    bill_requested: number; out_of_service: number;
  };
  low_stock_alerts?: LowStockAlert[] | number;
}

/** Le reçu est un JSON libre renvoyé par le backend ; on l'affiche de façon tolérante. */
export type Receipt = Record<string, unknown>;

export interface AuditEntry {
  id: number;
  [key: string]: unknown;
}

export type TableStatus = 'FREE' | 'OCCUPIED' | 'RESERVED' | 'BILL_REQUESTED' | 'OUT_OF_SERVICE';
export interface DiningArea { id: number; name: string; is_active: boolean; sort_order: number }
export interface RestaurantTable {
  id: number; area_id: number; area_name: string | null; name: string; capacity: number;
  status: TableStatus; waiter_id: number | null; pos_x: number; pos_y: number;
  active_order_id: number | null;
}
export type ReservationStatus = 'PENDING' | 'CONFIRMED' | 'SEATED' | 'CANCELLED' | 'NO_SHOW';
export interface Reservation {
  id: number; table_id: number | null; table_name: string | null; customer_name: string;
  phone: string | null; party_size: number; starts_at: string; ends_at: string;
  status: ReservationStatus; notes: string | null; order_id: number | null;
  order?: Order;
}
export interface StaffMember { id: number; username?: string; full_name: string; roles: string[] }

export interface Ingredient {
  id: number; name: string; unit: string; current_stock: string; min_stock: string;
  unit_cost: string; supplier_id: number | null; supplier_name: string | null;
  is_active: boolean; low_stock: boolean; stock_value: string;
}
export interface StockMovement {
  id: number; ingredient_id: number; ingredient_name: string | null; unit: string | null;
  movement_type: string; quantity_delta: string; quantity_after: string;
  unit_cost: string | null; reason: string | null; reference_type: string | null;
  reference_id: number | null; created_at: string | null;
}
export interface RecipeLine {
  id: number; ingredient_id: number; ingredient_name: string; unit: string;
  quantity: string; waste_percent: string; effective_quantity: string;
  unit_cost: string; line_cost: string; current_stock: string;
}
export interface Recipe {
  product_id: number; product_name: string; price: string; recipe_cost: string;
  margin: string; margin_percent: string; items: RecipeLine[];
}
export interface Supplier {
  id: number; name: string; contact_name: string | null; phone: string | null;
  email: string | null; address: string | null; notes: string | null; is_active: boolean;
}
export interface PurchaseItem {
  id: number; ingredient_id: number; ingredient_name: string | null; unit: string | null;
  quantity_ordered: string; quantity_received: string; unit_cost: string; line_total: string;
}
export interface PurchaseOrder {
  id: number; order_number: string; supplier_id: number; supplier_name: string | null;
  status: string; total: string; notes: string | null;
  created_at: string | null; received_at: string | null; items: PurchaseItem[];
}

export interface QrSettings {
  qr_ordering_enabled: boolean;
  qr_requires_staff_confirmation: boolean;
  qr_takeaway_enabled: boolean;
  qr_public_base_url: string;
}
export interface QrTableStatus {
  table_id: number; table_name: string; area_name: string | null; table_status: string;
  has_token: boolean; is_active: boolean; expires_at: string | null;
  created_at: string | null; last_used_at: string | null;
}
export interface PublicMenuProduct {
  id: number; name: string; description: string | null; price: string; tax_rate: string;
  image_url?: string | null;
}
export interface PublicMenu {
  restaurant_name: string; currency: string; kind: string; table_name: string | null;
  requires_staff_confirmation: boolean;
  categories: { id: number; name: string; products: PublicMenuProduct[] }[];
}
export interface PublicOrderResult {
  order_number: string; status: string; order_type: string; table_name: string | null;
  subtotal: string; tax_total: string; total: string; duplicate: boolean;
  tracking_token?: string;
  items: { product_name: string; quantity: number; unit_price: string; line_total: string; note: string | null }[];
}
export interface StaffNotification {
  id: number; type: string; title: string; message: string;
  order_id: number | null; is_read: boolean; created_at: string | null;
  entity_type?: string | null; entity_id?: number | null;
  priority?: string;
}
export interface NotificationPreference { type: string; enabled: boolean }

/* ---- Milestone 6 : sauvegardes ---- */
export interface BackupRecord {
  id: number; filename: string | null; kind: string; status: string;
  dialect: string; encrypted: boolean; size_bytes: number | null;
  sha256: string | null; error: string | null;
  created_at: string | null; verified_at: string | null;
  restored_at: string | null;
  manifest: {
    created_at?: string; app_version?: string;
    table_counts?: Record<string, number>;
    alembic_revision?: string | null;
  };
}
export interface BackupSettings {
  backup_enabled: boolean; backup_interval_hours: number;
  backup_retention_count: number; encryption_enabled: boolean;
}

/* ---- Milestone 4+5 : caisse, clients, livraison, employés, rapports ---- */
/** Montants : Decimal sérialisés en chaînes par le backend. */
export type Money = string;

export interface CashSession {
  id: number; status: string; opening_float: Money;
  opened_by: number | null; opened_by_name: string | null; opened_at: string | null;
  closed_by: number | null; closed_at: string | null;
  counted_cash: Money | null; expected_cash: Money | null; variance: Money | null;
  notes: string | null;
  cash_sales: Money; card_sales: Money; mixed_sales: Money; refunds: Money;
  movements_in: Money; movements_out: Money;
}
export type CashMovementType = 'IN' | 'OUT' | 'EXPENSE' | 'WITHDRAWAL';
export interface ZReport extends CashSession {
  payments_by_method: { CASH: Money; CARD: Money; MIXED: Money };
  orders_count: number; refunds_total: Money;
}

export interface Customer {
  id: number; name: string; phone: string | null; email: string | null;
  address: string | null; notes: string | null; loyalty_points: number;
  orders_count: number; total_spent: Money; is_active: boolean; created_at: string | null;
}
export interface CustomerOrder {
  id: number; order_number: string; status: string; total: Money;
  payment_status: string; created_at: string | null;
}
export interface LoyaltyTransaction {
  id: number; points_delta: number; reason: string | null;
  order_id: number | null; created_at: string | null;
}
export interface CustomerDetail extends Customer {
  orders: CustomerOrder[]; loyalty_transactions: LoyaltyTransaction[];
}
export interface CustomerPayload {
  name: string; phone?: string | null; email?: string | null;
  address?: string | null; notes?: string | null;
}

export interface DeliveryZone {
  id: number; name: string; fee: Money; min_order: Money;
  estimated_minutes: number; is_active: boolean;
}
export type DeliveryStatus =
  | 'PENDING' | 'ASSIGNED' | 'PICKED_UP' | 'ON_THE_WAY' | 'DELIVERED' | 'CANCELLED' | 'FAILED';
export interface Delivery {
  id: number; order_id: number; order_number: string | null; order_total: Money | null;
  payment_status: string | null; customer_id: number | null; customer_name: string | null;
  zone_id: number | null; zone_name: string | null;
  driver_id: number | null; driver_name: string | null;
  address: string | null; phone: string | null; fee: Money;
  status: DeliveryStatus; payment_on_delivery: boolean; notes: string | null;
  created_at: string | null; assigned_at: string | null;
  picked_up_at: string | null; delivered_at: string | null;
}
export interface DeliveryDriver { id: number; full_name: string; username: string }

export interface Employee {
  id: number; user_id: number | null; username: string | null; full_name: string;
  phone: string | null; email: string | null; position: string | null;
  hire_date: string | null; base_salary: Money | null; is_active: boolean; roles: string[];
}
export interface EmployeePayload {
  full_name: string; phone?: string | null; email?: string | null; position?: string | null;
  hire_date?: string | null; base_salary?: number | null;
  username?: string; password?: string; roles?: string[];
}
export interface Shift {
  id: number; employee_id: number; employee_name: string | null;
  starts_at: string; ends_at: string; role_label: string | null;
  status: string; notes: string | null;
}
export interface Attendance {
  id: number; employee_id: number; employee_name: string | null;
  clock_in: string | null; clock_out: string | null;
  worked_minutes: number | null; notes: string | null;
}

export interface SalesReport {
  orders_count: number; revenue: Money; tax_total: Money; discount_total: Money;
  delivery_fees: Money; average_order: Money;
  by_day: { day: string; orders: number; revenue: Money }[];
  by_product: { name: string; quantity: number; revenue: Money }[];
  by_category: { name: string; quantity: number; revenue: Money }[];
  by_waiter: { name: string; orders: number; revenue: Money }[];
  by_payment_method: { method: string; count: number; amount: Money }[];
}
export interface TaxReport {
  taxable_base: Money; tax_total: Money;
  by_rate: { rate: string | number; base: Money; tax: Money }[];
}
export interface InventoryReport {
  total_value: Money; low_stock_count: number;
  items: { name: string; unit: string; current_stock: string | number;
    min_stock: string | number; unit_cost: Money; value: Money; low_stock: boolean }[];
}

/* ---- Milestone 8 : installation, matériel, e-mail de rapport ---- */
export interface RestaurantProfile {
  name: string;
  address: string | null;
  phone: string | null;
  email: string | null;
  currency: string;
  receipt_footer: string | null;
}

export interface SetupStatus {
  needs_setup: boolean;
  has_admin: boolean;
  setup_completed: boolean;
  restaurant: RestaurantProfile;
}

export interface SetupInitializePayload {
  restaurant: {
    name: string;
    address?: string;
    phone?: string;
    email?: string;
    currency: string;
  };
  admin: { username: string; full_name: string; password: string };
}

export type HardwareMode = 'simulated' | 'network';
export type PrintTarget = 'receipt' | 'kitchen';
export type PrintJobStatus = 'SIMULATED' | 'SENT' | 'FAILED';

export interface PrintJob {
  id: number;
  kind: string;
  target: string;
  status: PrintJobStatus;
  order_id: number | null;
  payload_text: string | null;
  error: string | null;
  created_by: number | string | null;
  created_at: string | null;
  sent_at: string | null;
}

export interface HardwarePrinterStatus {
  host: string | null;
  port: number | null;
  configured: boolean;
}

export interface HardwareStatus {
  mode: HardwareMode;
  paper_width_mm: number;
  cash_drawer_enabled: boolean;
  receipt_printer: HardwarePrinterStatus;
  kitchen_printer: HardwarePrinterStatus;
  recent_jobs: PrintJob[];
}

export interface HardwareConfig {
  mode: HardwareMode;
  printer_host: string | null;
  printer_port: number | null;
  kitchen_printer_host: string | null;
  kitchen_printer_port: number | null;
  paper_width_mm: 58 | 80;
  cash_drawer_enabled: boolean;
}

export interface BarcodeLookup {
  code: string;
  checksum_valid: boolean;
  product: Product | null;
}

export interface ReportEmailSettings {
  enabled: boolean;
  recipients: string[];
  frequency: 'daily' | 'weekly';
  hour: number;
  mode: string;
  last_sent_on: string | null;
}

export interface ReportEmailSendResult {
  status: 'SIMULATED' | 'SENT';
  adapter: string;
  recipients: string[];
  filename: string | null;
  outbox_file: string | null;
}

/* ---- Tâches serveur (waiter tasks) ---- */
export interface TaskWaiter {
  id: number;
  username?: string | null;
  full_name?: string | null;
}

export interface TaskTable {
  id: number;
  name: string;
  area_name?: string | null;
  status?: TableStatus | string | null;
  capacity?: number | null;
  active_order_number?: string | null;
  active_order_id?: number | null;
  waiter_id?: number | null;
}

export interface TaskReservation {
  id: number;
  customer_name?: string | null;
  party_size?: number | null;
  starts_at?: string | null;
  ends_at?: string | null;
  table_id?: number | null;
  table_name?: string | null;
  status?: ReservationStatus | string | null;
  phone?: string | null;
  notes?: string | null;
}

export interface TaskCounts {
  tables?: number;
  qr_to_confirm?: number;
  ready_to_serve?: number;
  active_orders?: number;
  reservations?: number;
  unassigned?: number;
}

export interface WaiterTasks {
  waiter: TaskWaiter;
  tables: TaskTable[];
  qr_to_confirm: Order[];
  ready_to_serve: Order[];
  active_orders: Order[];
  reservations_to_seat: TaskReservation[];
  unassigned_pool?: Order[];
  counts?: TaskCounts;
}

/** Entrée « par serveur » de la vue manager (même forme, sans le pool). */
export type WaiterTasksEntry = WaiterTasks;

export interface TasksOverview {
  waiters: WaiterTasksEntry[];
  unassigned_pool?: Order[];
}
