from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import String, Boolean, ForeignKey, Table, Column, Numeric, Integer, DateTime, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base

def now(): return datetime.now(timezone.utc)
user_roles=Table("user_roles",Base.metadata,Column("user_id",ForeignKey("users.id"),primary_key=True),Column("role_id",ForeignKey("roles.id"),primary_key=True))
role_permissions=Table("role_permissions",Base.metadata,Column("role_id",ForeignKey("roles.id"),primary_key=True),Column("permission_id",ForeignKey("permissions.id"),primary_key=True))

class Permission(Base):
    __tablename__="permissions"; id:Mapped[int]=mapped_column(primary_key=True); name:Mapped[str]=mapped_column(String(100),unique=True)
class Role(Base):
    __tablename__="roles"; id:Mapped[int]=mapped_column(primary_key=True); name:Mapped[str]=mapped_column(String(50),unique=True)
    permissions:Mapped[list["Permission"]]=relationship("Permission",secondary=role_permissions)
class User(Base):
    __tablename__="users"; id:Mapped[int]=mapped_column(primary_key=True)
    username:Mapped[str]=mapped_column(String(80),unique=True,index=True)
    full_name:Mapped[str]=mapped_column(String(120),default="")
    password_hash:Mapped[str]=mapped_column(String(255))
    is_active:Mapped[bool]=mapped_column(Boolean,default=True)
    failed_attempts:Mapped[int]=mapped_column(Integer,default=0)
    locked_until:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    roles:Mapped[list["Role"]]=relationship("Role",secondary=user_roles)
    @property
    def role_names(self): return [r.name for r in self.roles]
    @property
    def permission_names(self):
        s=set()
        for r in self.roles:
            for p in r.permissions: s.add(p.name)
        return sorted(s)
class Category(Base):
    __tablename__="categories"; id:Mapped[int]=mapped_column(primary_key=True); name:Mapped[str]=mapped_column(String(120),unique=True)
class Product(Base):
    __tablename__="products"; id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(160)); description:Mapped[str|None]=mapped_column(Text,nullable=True)
    category_id:Mapped[int]=mapped_column(ForeignKey("categories.id"))
    price:Mapped[Decimal]=mapped_column(Numeric(12,2)); tax_rate:Mapped[Decimal]=mapped_column(Numeric(5,2),default=Decimal("10"))
    is_available:Mapped[bool]=mapped_column(Boolean,default=True); deleted_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    barcode:Mapped[str|None]=mapped_column(String(64),unique=True,nullable=True,index=True)
    image_url:Mapped[str|None]=mapped_column(String(500),nullable=True)
    category:Mapped[Category]=relationship()
class Order(Base):
    __tablename__="orders"; id:Mapped[int]=mapped_column(primary_key=True)
    order_number:Mapped[str]=mapped_column(String(30),unique=True,index=True)
    order_type:Mapped[str]=mapped_column(String(20)); table_number:Mapped[str|None]=mapped_column(String(20),nullable=True)
    customer_name:Mapped[str|None]=mapped_column(String(120),nullable=True)
    customer_id:Mapped[int|None]=mapped_column(ForeignKey("customers.id"),nullable=True,index=True)
    delivery_fee:Mapped[Decimal]=mapped_column(Numeric(12,2),default=Decimal("0"))
    status:Mapped[str]=mapped_column(String(30),default="DRAFT")
    discount_percent:Mapped[Decimal]=mapped_column(Numeric(5,2),default=Decimal("0"))
    subtotal:Mapped[Decimal]=mapped_column(Numeric(12,2)); tax_total:Mapped[Decimal]=mapped_column(Numeric(12,2))
    discount_total:Mapped[Decimal]=mapped_column(Numeric(12,2)); total:Mapped[Decimal]=mapped_column(Numeric(12,2))
    created_by:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    table_id:Mapped[int|None]=mapped_column(ForeignKey("restaurant_tables.id"),nullable=True,index=True)
    waiter_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    cancel_reason:Mapped[str|None]=mapped_column(Text,nullable=True)
    source:Mapped[str]=mapped_column(String(20),default="POS")  # POS QR RESERVATION
    idempotency_key:Mapped[str|None]=mapped_column(String(80),unique=True,nullable=True,index=True)
    tracking_token_hash:Mapped[str|None]=mapped_column(String(80),unique=True,nullable=True,index=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now,onupdate=now)
    items:Mapped[list["OrderItem"]]=relationship("OrderItem",back_populates="order",cascade="all,delete-orphan")
    payments:Mapped[list["Payment"]]=relationship("Payment",back_populates="order",cascade="all,delete-orphan")
    @property
    def amount_paid(self): return sum((Decimal(str(p.amount)) for p in self.payments),Decimal("0"))
    @property
    def payment_status(self):
        paid=self.amount_paid
        if paid<=0:
            return "REFUNDED" if any(Decimal(str(p.amount))<0 for p in self.payments) else "UNPAID"
        if paid>=Decimal(str(self.total)): return "PAID"
        return "PARTIAL"
class OrderItem(Base):
    __tablename__="order_items"; id:Mapped[int]=mapped_column(primary_key=True)
    order_id:Mapped[int]=mapped_column(ForeignKey("orders.id")); product_id:Mapped[int|None]=mapped_column(ForeignKey("products.id"),nullable=True)
    product_name:Mapped[str]=mapped_column(String(160)); unit_price:Mapped[Decimal]=mapped_column(Numeric(12,2))
    tax_rate:Mapped[Decimal]=mapped_column(Numeric(5,2),default=Decimal("10")); quantity:Mapped[int]=mapped_column(Integer)
    note:Mapped[str|None]=mapped_column(Text,nullable=True); line_total:Mapped[Decimal]=mapped_column(Numeric(12,2))
    order:Mapped[Order]=relationship(back_populates="items")
class Payment(Base):
    __tablename__="payments"; id:Mapped[int]=mapped_column(primary_key=True)
    order_id:Mapped[int]=mapped_column(ForeignKey("orders.id")); method:Mapped[str]=mapped_column(String(20))
    amount:Mapped[Decimal]=mapped_column(Numeric(12,2)); created_by:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    cash_session_id:Mapped[int|None]=mapped_column(ForeignKey("cash_sessions.id"),nullable=True,index=True)
    reason:Mapped[str|None]=mapped_column(Text,nullable=True)  # refunds: mandatory reason, never deleted
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    order:Mapped[Order]=relationship(back_populates="payments")
class AuditLog(Base):
    __tablename__="audit_logs"; id:Mapped[int]=mapped_column(primary_key=True)
    user_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    action:Mapped[str]=mapped_column(String(80)); entity:Mapped[str]=mapped_column(String(80))
    entity_id:Mapped[str|None]=mapped_column(String(80),nullable=True)
    audit_metadata:Mapped[dict|None]=mapped_column("metadata",JSON,nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class RevokedToken(Base):
    __tablename__="revoked_tokens"; id:Mapped[int]=mapped_column(primary_key=True)
    jti:Mapped[str]=mapped_column(String(80),unique=True,index=True); expires_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)

class DiningArea(Base):
    __tablename__="dining_areas"; id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(120),unique=True)
    is_active:Mapped[bool]=mapped_column(Boolean,default=True)
    sort_order:Mapped[int]=mapped_column(Integer,default=0)
class RestaurantTable(Base):
    __tablename__="restaurant_tables"; id:Mapped[int]=mapped_column(primary_key=True)
    area_id:Mapped[int]=mapped_column(ForeignKey("dining_areas.id"),index=True)
    name:Mapped[str]=mapped_column(String(40))
    capacity:Mapped[int]=mapped_column(Integer,default=2)
    status:Mapped[str]=mapped_column(String(30),default="FREE")  # FREE OCCUPIED RESERVED BILL_REQUESTED OUT_OF_SERVICE
    waiter_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    pos_x:Mapped[int]=mapped_column(Integer,default=0); pos_y:Mapped[int]=mapped_column(Integer,default=0)
    deleted_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    area:Mapped[DiningArea]=relationship()
class Reservation(Base):
    __tablename__="reservations"; id:Mapped[int]=mapped_column(primary_key=True)
    table_id:Mapped[int|None]=mapped_column(ForeignKey("restaurant_tables.id"),nullable=True,index=True)
    customer_name:Mapped[str]=mapped_column(String(120)); phone:Mapped[str|None]=mapped_column(String(30),nullable=True)
    party_size:Mapped[int]=mapped_column(Integer)
    starts_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),index=True)
    ends_at:Mapped[datetime]=mapped_column(DateTime(timezone=True))
    status:Mapped[str]=mapped_column(String(20),default="PENDING")  # PENDING CONFIRMED SEATED CANCELLED NO_SHOW
    notes:Mapped[str|None]=mapped_column(Text,nullable=True)
    order_id:Mapped[int|None]=mapped_column(ForeignKey("orders.id"),nullable=True)
    created_by:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    reminder_sent_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    table:Mapped[RestaurantTable|None]=relationship()

# --- Milestone 3: inventory, recipes, suppliers, purchases ---
from sqlalchemy import UniqueConstraint, CheckConstraint
class Supplier(Base):
    __tablename__="suppliers"; id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(160),unique=True); contact_name:Mapped[str|None]=mapped_column(String(120),nullable=True)
    phone:Mapped[str|None]=mapped_column(String(30),nullable=True); email:Mapped[str|None]=mapped_column(String(160),nullable=True)
    address:Mapped[str|None]=mapped_column(Text,nullable=True); notes:Mapped[str|None]=mapped_column(Text,nullable=True)
    is_active:Mapped[bool]=mapped_column(Boolean,default=True); deleted_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class Ingredient(Base):
    __tablename__="ingredients"; id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(160),unique=True,index=True)
    unit:Mapped[str]=mapped_column(String(20))  # kg g L ml piece botte boite
    current_stock:Mapped[Decimal]=mapped_column(Numeric(14,3),default=Decimal("0"))
    min_stock:Mapped[Decimal]=mapped_column(Numeric(14,3),default=Decimal("0"))
    unit_cost:Mapped[Decimal]=mapped_column(Numeric(12,4),default=Decimal("0"))  # MAD per unit
    supplier_id:Mapped[int|None]=mapped_column(ForeignKey("suppliers.id"),nullable=True)
    is_active:Mapped[bool]=mapped_column(Boolean,default=True); deleted_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    supplier:Mapped[Supplier|None]=relationship()
    @property
    def is_low_stock(self): return Decimal(str(self.current_stock))<=Decimal(str(self.min_stock))
class StockMovement(Base):
    __tablename__="stock_movements"; id:Mapped[int]=mapped_column(primary_key=True)
    ingredient_id:Mapped[int]=mapped_column(ForeignKey("ingredients.id"),index=True)
    movement_type:Mapped[str]=mapped_column(String(30),index=True)  # IN OUT ADJUSTMENT WASTE ORDER_DEDUCTION PURCHASE
    quantity_delta:Mapped[Decimal]=mapped_column(Numeric(14,3))
    quantity_after:Mapped[Decimal]=mapped_column(Numeric(14,3))
    unit_cost:Mapped[Decimal|None]=mapped_column(Numeric(12,4),nullable=True)
    reason:Mapped[str|None]=mapped_column(Text,nullable=True)
    reference_type:Mapped[str|None]=mapped_column(String(40),nullable=True)
    reference_id:Mapped[int|None]=mapped_column(Integer,nullable=True,index=True)
    created_by:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now,index=True)
    ingredient:Mapped[Ingredient]=relationship()
class RecipeItem(Base):
    __tablename__="recipe_items"; __table_args__=(UniqueConstraint("product_id","ingredient_id"),)
    id:Mapped[int]=mapped_column(primary_key=True)
    product_id:Mapped[int]=mapped_column(ForeignKey("products.id"),index=True)
    ingredient_id:Mapped[int]=mapped_column(ForeignKey("ingredients.id"),index=True)
    quantity:Mapped[Decimal]=mapped_column(Numeric(14,3))  # per product unit, ingredient unit
    waste_percent:Mapped[Decimal]=mapped_column(Numeric(5,2),default=Decimal("0"))
    ingredient:Mapped[Ingredient]=relationship(); product:Mapped[Product]=relationship()
class PurchaseOrder(Base):
    __tablename__="purchase_orders"; id:Mapped[int]=mapped_column(primary_key=True)
    order_number:Mapped[str]=mapped_column(String(30),unique=True,index=True)
    supplier_id:Mapped[int]=mapped_column(ForeignKey("suppliers.id"),index=True)
    status:Mapped[str]=mapped_column(String(30),default="DRAFT")  # DRAFT SENT PARTIALLY_RECEIVED RECEIVED CANCELLED
    total:Mapped[Decimal]=mapped_column(Numeric(12,2),default=Decimal("0"))
    notes:Mapped[str|None]=mapped_column(Text,nullable=True)
    created_by:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    received_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    supplier:Mapped[Supplier]=relationship()
    items:Mapped[list["PurchaseOrderItem"]]=relationship("PurchaseOrderItem",back_populates="purchase_order",cascade="all,delete-orphan")
class PurchaseOrderItem(Base):
    __tablename__="purchase_order_items"; id:Mapped[int]=mapped_column(primary_key=True)
    purchase_order_id:Mapped[int]=mapped_column(ForeignKey("purchase_orders.id"),index=True)
    ingredient_id:Mapped[int]=mapped_column(ForeignKey("ingredients.id"))
    quantity_ordered:Mapped[Decimal]=mapped_column(Numeric(14,3))
    quantity_received:Mapped[Decimal]=mapped_column(Numeric(14,3),default=Decimal("0"))
    unit_cost:Mapped[Decimal]=mapped_column(Numeric(12,4))
    line_total:Mapped[Decimal]=mapped_column(Numeric(12,2))
    ingredient:Mapped[Ingredient]=relationship()
    purchase_order:Mapped[PurchaseOrder]=relationship(back_populates="items")

# --- QR ordering ---
class AppSetting(Base):
    __tablename__="app_settings"; key:Mapped[str]=mapped_column(String(80),primary_key=True)
    value:Mapped[str]=mapped_column(Text,default="")
    updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now,onupdate=now)
class TableQrToken(Base):
    __tablename__="table_qr_tokens"; id:Mapped[int]=mapped_column(primary_key=True)
    table_id:Mapped[int|None]=mapped_column(ForeignKey("restaurant_tables.id"),nullable=True,index=True)
    kind:Mapped[str]=mapped_column(String(20),default="TABLE")  # TABLE TAKEAWAY
    token_hash:Mapped[str]=mapped_column(String(80),unique=True,index=True)
    is_active:Mapped[bool]=mapped_column(Boolean,default=True,index=True)
    expires_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    created_by:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    last_used_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    table:Mapped[RestaurantTable|None]=relationship()
class StaffNotification(Base):
    __tablename__="staff_notifications"; id:Mapped[int]=mapped_column(primary_key=True)
    type:Mapped[str]=mapped_column(String(40),index=True)
    title:Mapped[str]=mapped_column(String(160)); message:Mapped[str]=mapped_column(Text,default="")
    order_id:Mapped[int|None]=mapped_column(ForeignKey("orders.id"),nullable=True,index=True)
    # Legacy global flag (pre-M6). Per-user read state lives in
    # notification_reads; is_read is kept for backward compatibility only.
    is_read:Mapped[bool]=mapped_column(Boolean,default=False,index=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now,index=True)
    # --- Milestone 6 ---
    entity_type:Mapped[str|None]=mapped_column(String(40),nullable=True)
    entity_id:Mapped[int|None]=mapped_column(Integer,nullable=True,index=True)
    # Roles allowed to see it (JSON list); empty/NULL = all staff with
    # notifications.view. SUPER_ADMIN always sees everything.
    target_roles:Mapped[list|None]=mapped_column(JSON,nullable=True)
    # Unique guard against duplicate generation (scans, retries).
    dedupe_key:Mapped[str|None]=mapped_column(String(160),unique=True,nullable=True,index=True)
    priority:Mapped[str]=mapped_column(String(20),default="NORMAL")  # NORMAL HIGH
    # --- Waiter tasks: user-targeted notification. When set, ONLY this
    # user sees it (not even SUPER_ADMIN); target_roles is then ignored.
    target_user_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True,index=True)

# --- Milestone 4: cash, customers/loyalty, delivery, employees ---
class CashSession(Base):
    __tablename__="cash_sessions"; id:Mapped[int]=mapped_column(primary_key=True)
    status:Mapped[str]=mapped_column(String(20),default="OPEN",index=True)  # OPEN CLOSED
    opening_float:Mapped[Decimal]=mapped_column(Numeric(12,2),default=Decimal("0"))
    opened_by:Mapped[int]=mapped_column(ForeignKey("users.id"))
    opened_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    closed_by:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    closed_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    counted_cash:Mapped[Decimal|None]=mapped_column(Numeric(12,2),nullable=True)
    expected_cash:Mapped[Decimal|None]=mapped_column(Numeric(12,2),nullable=True)
    variance:Mapped[Decimal|None]=mapped_column(Numeric(12,2),nullable=True)
    notes:Mapped[str|None]=mapped_column(Text,nullable=True)
class CashMovement(Base):
    """Append-only cash drawer movements (never edited/deleted)."""
    __tablename__="cash_movements"; id:Mapped[int]=mapped_column(primary_key=True)
    session_id:Mapped[int]=mapped_column(ForeignKey("cash_sessions.id"),index=True)
    movement_type:Mapped[str]=mapped_column(String(20))  # IN OUT EXPENSE WITHDRAWAL
    amount:Mapped[Decimal]=mapped_column(Numeric(12,2))  # always positive; sign from type
    reason:Mapped[str]=mapped_column(Text)
    created_by:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class Customer(Base):
    __tablename__="customers"; id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(160),index=True)
    phone:Mapped[str|None]=mapped_column(String(30),unique=True,nullable=True,index=True)
    email:Mapped[str|None]=mapped_column(String(160),nullable=True)
    address:Mapped[str|None]=mapped_column(Text,nullable=True)
    notes:Mapped[str|None]=mapped_column(Text,nullable=True)
    loyalty_points:Mapped[int]=mapped_column(Integer,default=0)
    is_active:Mapped[bool]=mapped_column(Boolean,default=True)
    deleted_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class LoyaltyTransaction(Base):
    """Append-only loyalty ledger; balance on Customer is the cached sum."""
    __tablename__="loyalty_transactions"; id:Mapped[int]=mapped_column(primary_key=True)
    customer_id:Mapped[int]=mapped_column(ForeignKey("customers.id"),index=True)
    order_id:Mapped[int|None]=mapped_column(ForeignKey("orders.id"),nullable=True,index=True)
    points_delta:Mapped[int]=mapped_column(Integer)
    reason:Mapped[str]=mapped_column(Text)
    created_by:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class DeliveryZone(Base):
    __tablename__="delivery_zones"; id:Mapped[int]=mapped_column(primary_key=True)
    name:Mapped[str]=mapped_column(String(120),unique=True)
    fee:Mapped[Decimal]=mapped_column(Numeric(12,2),default=Decimal("0"))
    min_order:Mapped[Decimal]=mapped_column(Numeric(12,2),default=Decimal("0"))
    estimated_minutes:Mapped[int]=mapped_column(Integer,default=30)
    is_active:Mapped[bool]=mapped_column(Boolean,default=True)
class Delivery(Base):
    __tablename__="deliveries"; id:Mapped[int]=mapped_column(primary_key=True)
    order_id:Mapped[int]=mapped_column(ForeignKey("orders.id"),unique=True,index=True)
    customer_id:Mapped[int|None]=mapped_column(ForeignKey("customers.id"),nullable=True)
    zone_id:Mapped[int|None]=mapped_column(ForeignKey("delivery_zones.id"),nullable=True)
    driver_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True,index=True)
    address:Mapped[str]=mapped_column(Text); phone:Mapped[str|None]=mapped_column(String(30),nullable=True)
    fee:Mapped[Decimal]=mapped_column(Numeric(12,2),default=Decimal("0"))  # snapshot of zone fee
    status:Mapped[str]=mapped_column(String(20),default="PENDING",index=True)
    # PENDING ASSIGNED PICKED_UP ON_THE_WAY DELIVERED CANCELLED FAILED
    payment_on_delivery:Mapped[bool]=mapped_column(Boolean,default=False)
    notes:Mapped[str|None]=mapped_column(Text,nullable=True)
    created_by:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    assigned_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    picked_up_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    delivered_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    order:Mapped[Order]=relationship(); zone:Mapped[DeliveryZone|None]=relationship()
    customer:Mapped[Customer|None]=relationship()
class Employee(Base):
    __tablename__="employees"; id:Mapped[int]=mapped_column(primary_key=True)
    user_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),unique=True,nullable=True)
    full_name:Mapped[str]=mapped_column(String(160),index=True)
    phone:Mapped[str|None]=mapped_column(String(30),nullable=True)
    email:Mapped[str|None]=mapped_column(String(160),nullable=True)
    position:Mapped[str|None]=mapped_column(String(120),nullable=True)
    hire_date:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    base_salary:Mapped[Decimal]=mapped_column(Numeric(12,2),default=Decimal("0"))
    is_active:Mapped[bool]=mapped_column(Boolean,default=True)
    deleted_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    user:Mapped[User|None]=relationship()
class Shift(Base):
    __tablename__="shifts"; id:Mapped[int]=mapped_column(primary_key=True)
    employee_id:Mapped[int]=mapped_column(ForeignKey("employees.id"),index=True)
    starts_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),index=True)
    ends_at:Mapped[datetime]=mapped_column(DateTime(timezone=True))
    role_label:Mapped[str|None]=mapped_column(String(120),nullable=True)
    status:Mapped[str]=mapped_column(String(20),default="SCHEDULED")  # SCHEDULED CANCELLED
    notes:Mapped[str|None]=mapped_column(Text,nullable=True)
    employee:Mapped[Employee]=relationship()
class Attendance(Base):
    __tablename__="attendance"; id:Mapped[int]=mapped_column(primary_key=True)
    employee_id:Mapped[int]=mapped_column(ForeignKey("employees.id"),index=True)
    clock_in:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    clock_out:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    notes:Mapped[str|None]=mapped_column(Text,nullable=True)
    employee:Mapped[Employee]=relationship()

# --- Milestone 6: notifications, backup, real-time events ---
class NotificationRead(Base):
    """Per-user read state (one row per user who read a notification)."""
    __tablename__="notification_reads"
    __table_args__=(UniqueConstraint("notification_id","user_id"),)
    id:Mapped[int]=mapped_column(primary_key=True)
    notification_id:Mapped[int]=mapped_column(ForeignKey("staff_notifications.id"),index=True)
    user_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    read_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
class NotificationPreference(Base):
    """Per-user opt-out per notification type (absent row = enabled)."""
    __tablename__="notification_preferences"
    __table_args__=(UniqueConstraint("user_id","type"),)
    id:Mapped[int]=mapped_column(primary_key=True)
    user_id:Mapped[int]=mapped_column(ForeignKey("users.id"),index=True)
    type:Mapped[str]=mapped_column(String(40),index=True)
    enabled:Mapped[bool]=mapped_column(Boolean,default=True)
class BackupRecord(Base):
    """One backup attempt. SUCCESS only after integrity verification."""
    __tablename__="backup_records"; id:Mapped[int]=mapped_column(primary_key=True)
    filename:Mapped[str|None]=mapped_column(String(255),nullable=True)  # basename only
    kind:Mapped[str]=mapped_column(String(20),default="MANUAL")  # MANUAL SCHEDULED SAFEGUARD
    status:Mapped[str]=mapped_column(String(20),default="FAILED",index=True)  # SUCCESS FAILED
    dialect:Mapped[str]=mapped_column(String(20),default="sqlite")  # sqlite postgresql
    encrypted:Mapped[bool]=mapped_column(Boolean,default=False)
    size_bytes:Mapped[int|None]=mapped_column(Integer,nullable=True)
    sha256:Mapped[str|None]=mapped_column(String(80),nullable=True)
    manifest:Mapped[dict|None]=mapped_column(JSON,nullable=True)
    error:Mapped[str|None]=mapped_column(Text,nullable=True)
    created_by:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now,index=True)
    verified_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    restored_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    restored_by:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
class RealtimeEvent(Base):
    """Persisted event log so WebSocket clients can resume after disconnect."""
    __tablename__="realtime_events"; id:Mapped[int]=mapped_column(primary_key=True)
    type:Mapped[str]=mapped_column(String(60),index=True)
    entity_type:Mapped[str|None]=mapped_column(String(40),nullable=True)
    entity_id:Mapped[int|None]=mapped_column(Integer,nullable=True,index=True)
    payload:Mapped[dict|None]=mapped_column(JSON,nullable=True)
    target_roles:Mapped[list|None]=mapped_column(JSON,nullable=True)
    # User-targeted event (waiter tasks): only this user receives it.
    target_user_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True,index=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now,index=True)

# --- Milestone 8: hardware print jobs ---
class PrintJob(Base):
    """One print/drawer attempt. SIMULATED is never reported as SENT."""
    __tablename__="print_jobs"; id:Mapped[int]=mapped_column(primary_key=True)
    kind:Mapped[str]=mapped_column(String(20),index=True)  # RECEIPT KITCHEN TEST CASH_DRAWER
    target:Mapped[str]=mapped_column(String(20),default="receipt")  # receipt kitchen
    status:Mapped[str]=mapped_column(String(20),default="SIMULATED",index=True)  # SIMULATED SENT FAILED
    order_id:Mapped[int|None]=mapped_column(ForeignKey("orders.id"),nullable=True,index=True)
    payload_text:Mapped[str]=mapped_column(Text,default="")
    error:Mapped[str|None]=mapped_column(Text,nullable=True)
    created_by:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now,index=True)
    sent_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
