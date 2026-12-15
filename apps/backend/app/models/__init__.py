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
    category:Mapped[Category]=relationship()
class Order(Base):
    __tablename__="orders"; id:Mapped[int]=mapped_column(primary_key=True)
    order_number:Mapped[str]=mapped_column(String(30),unique=True,index=True)
    order_type:Mapped[str]=mapped_column(String(20)); table_number:Mapped[str|None]=mapped_column(String(20),nullable=True)
    customer_name:Mapped[str|None]=mapped_column(String(120),nullable=True)
    status:Mapped[str]=mapped_column(String(30),default="DRAFT")
    discount_percent:Mapped[Decimal]=mapped_column(Numeric(5,2),default=Decimal("0"))
    subtotal:Mapped[Decimal]=mapped_column(Numeric(12,2)); tax_total:Mapped[Decimal]=mapped_column(Numeric(12,2))
    discount_total:Mapped[Decimal]=mapped_column(Numeric(12,2)); total:Mapped[Decimal]=mapped_column(Numeric(12,2))
    created_by:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    table_id:Mapped[int|None]=mapped_column(ForeignKey("restaurant_tables.id"),nullable=True,index=True)
    waiter_id:Mapped[int|None]=mapped_column(ForeignKey("users.id"),nullable=True)
    cancel_reason:Mapped[str|None]=mapped_column(Text,nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now)
    updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=now,onupdate=now)
    items:Mapped[list["OrderItem"]]=relationship("OrderItem",back_populates="order",cascade="all,delete-orphan")
    payments:Mapped[list["Payment"]]=relationship("Payment",back_populates="order",cascade="all,delete-orphan")
    @property
    def amount_paid(self): return sum((Decimal(str(p.amount)) for p in self.payments),Decimal("0"))
    @property
    def payment_status(self):
        paid=self.amount_paid
        if paid<=0: return "UNPAID"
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
    table:Mapped[RestaurantTable|None]=relationship()
