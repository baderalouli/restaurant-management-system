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
  items: { product_id: number; quantity: number; note?: string }[];
}

export interface DashboardSummary {
  today_revenue: string | number;
  today_orders: number;
  average_order_value: string | number;
  active_orders: number;
  popular_products: { name: string; quantity_sold: number }[];
  currency: string;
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
export interface StaffMember { id: number; full_name: string; roles: string[] }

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
}
