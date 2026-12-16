from decimal import Decimal
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
# Money serialized as string via custom serializers in routes (str(Decimal))
class LoginIn(BaseModel): username:str; password:str
class ChangePasswordIn(BaseModel): current_password:str; new_password:str=Field(min_length=8)
class CategoryIn(BaseModel): name:str=Field(min_length=1)
class ProductIn(BaseModel):
    name:str=Field(min_length=1); category_id:int; price:Decimal=Field(ge=0)
    tax_rate:Decimal=Decimal("10"); is_available:bool=True; description:Optional[str]=None
    barcode:Optional[str]=Field(default=None,max_length=64)
    image_url:Optional[str]=Field(default=None,max_length=500)
class ProductUpdate(BaseModel):
    name:Optional[str]=None; category_id:Optional[int]=None; price:Optional[Decimal]=Field(default=None,ge=0)
    tax_rate:Optional[Decimal]=None; is_available:Optional[bool]=None; description:Optional[str]=None
    barcode:Optional[str]=Field(default=None,max_length=64)
    image_url:Optional[str]=Field(default=None,max_length=500)
class OrderItemIn(BaseModel): product_id:int; quantity:int; note:Optional[str]=None
class OrderIn(BaseModel):
    order_type:str; table_number:Optional[str]=None; customer_name:Optional[str]=None
    table_id:Optional[int]=None; waiter_id:Optional[int]=None; customer_id:Optional[int]=None
    discount_percent:Decimal=Decimal("0"); items:List[OrderItemIn]
    idempotency_key:Optional[str]=Field(default=None,max_length=80)
class TransitionIn(BaseModel): to_status:str; reason:Optional[str]=None; stock_override:bool=False
class PaymentIn(BaseModel): method:str; amount:Decimal
def user_out(u): return {"id":u.id,"username":u.username,"full_name":u.full_name,"roles":u.role_names,"permissions":u.permission_names}
def money(v): return str(Decimal(str(v)).quantize(Decimal("0.01")))
def product_out(p): return {"id":p.id,"name":p.name,"category_id":p.category_id,"price":money(p.price),"tax_rate":money(p.tax_rate),"is_available":p.is_available,"description":p.description,"barcode":getattr(p,"barcode",None),"image_url":getattr(p,"image_url",None),"deleted_at":p.deleted_at.isoformat() if p.deleted_at else None}
def order_out(o):
    return {"id":o.id,"order_number":o.order_number,"order_type":o.order_type,"table_number":o.table_number,"customer_name":o.customer_name,
    "status":o.status,"discount_percent":money(o.discount_percent),"subtotal":money(o.subtotal),"tax_total":money(o.tax_total),
    "discount_total":money(o.discount_total),"total":money(o.total),"amount_paid":money(o.amount_paid),"payment_status":o.payment_status,
    "customer_id":getattr(o,"customer_id",None),"delivery_fee":money(getattr(o,"delivery_fee",0) or 0),"created_at":o.created_at.isoformat() if o.created_at else None,"source":getattr(o,"source","POS"),"table_id":getattr(o,"table_id",None),"waiter_id":getattr(o,"waiter_id",None),
    "items":[{"id":i.id,"product_id":i.product_id,"name":i.product_name,"product_name":i.product_name,"quantity":i.quantity,"unit_price":money(i.unit_price),"tax_rate":money(i.tax_rate),"line_total":money(i.line_total),"note":i.note} for i in o.items],
    "payments":[{"id":p.id,"method":p.method,"amount":money(p.amount),"reason":getattr(p,"reason",None),"created_at":p.created_at.isoformat() if p.created_at else None} for p in o.payments]}

class AreaIn(BaseModel): name:str=Field(min_length=1,max_length=120); sort_order:int=0
class TableIn(BaseModel):
    area_id:int; name:str=Field(min_length=1,max_length=40); capacity:int=Field(default=2,ge=1,le=100)
    waiter_id:Optional[int]=None; pos_x:int=0; pos_y:int=0
class TableUpdate(BaseModel):
    name:Optional[str]=None; capacity:Optional[int]=Field(default=None,ge=1,le=100)
    area_id:Optional[int]=None; waiter_id:Optional[int]=None; pos_x:Optional[int]=None; pos_y:Optional[int]=None
class TableStatusIn(BaseModel): status:str
class ReservationIn(BaseModel):
    customer_name:str=Field(min_length=1); phone:Optional[str]=None; party_size:int=Field(ge=1,le=100)
    starts_at:datetime; ends_at:datetime; table_id:Optional[int]=None; notes:Optional[str]=None
class ReservationUpdate(BaseModel):
    customer_name:Optional[str]=None; phone:Optional[str]=None; party_size:Optional[int]=Field(default=None,ge=1,le=100)
    starts_at:Optional[datetime]=None; ends_at:Optional[datetime]=None; table_id:Optional[int]=None; notes:Optional[str]=None
class TransferTableIn(BaseModel): table_id:int
class MergeIn(BaseModel): source_order_id:int
class SplitIn(BaseModel): item_ids:List[int]
def area_out(a): return {"id":a.id,"name":a.name,"is_active":a.is_active,"sort_order":a.sort_order}
def table_out(t,active_order_id=None):
    return {"id":t.id,"area_id":t.area_id,"area_name":t.area.name if t.area else None,"name":t.name,
    "capacity":t.capacity,"status":t.status,"waiter_id":t.waiter_id,"pos_x":t.pos_x,"pos_y":t.pos_y,
    "active_order_id":active_order_id}
def reservation_out(r):
    return {"id":r.id,"table_id":r.table_id,"table_name":r.table.name if r.table else None,
    "customer_name":r.customer_name,"phone":r.phone,"party_size":r.party_size,
    "starts_at":r.starts_at.isoformat(),"ends_at":r.ends_at.isoformat(),"status":r.status,
    "notes":r.notes,"order_id":r.order_id}

# --- Milestone 3 schemas ---
UNITS=["kg","g","L","ml","piece","botte","boite","sachet"]
def qty(v): return str(Decimal(str(v)).quantize(Decimal("0.001")))
def cost4(v): return str(Decimal(str(v)).quantize(Decimal("0.0001")))
class IngredientIn(BaseModel):
    name:str=Field(min_length=1,max_length=160); unit:str
    min_stock:Decimal=Field(default=Decimal("0"),ge=0); unit_cost:Decimal=Field(default=Decimal("0"),ge=0)
    initial_stock:Decimal=Field(default=Decimal("0"),ge=0); supplier_id:Optional[int]=None; is_active:bool=True
class IngredientUpdate(BaseModel):
    name:Optional[str]=Field(default=None,min_length=1); unit:Optional[str]=None
    min_stock:Optional[Decimal]=Field(default=None,ge=0); unit_cost:Optional[Decimal]=Field(default=None,ge=0)
    supplier_id:Optional[int]=None; is_active:Optional[bool]=None
class StockMovementIn(BaseModel):
    movement_type:str; quantity:Decimal; reason:str=Field(min_length=1)
    unit_cost:Optional[Decimal]=Field(default=None,ge=0); allow_negative:bool=False
class RecipeItemIn(BaseModel):
    ingredient_id:int; quantity:Decimal=Field(gt=0); waste_percent:Decimal=Field(default=Decimal("0"),ge=0,le=100)
class RecipeIn(BaseModel): items:List[RecipeItemIn]
class SupplierIn(BaseModel):
    name:str=Field(min_length=1,max_length=160); contact_name:Optional[str]=None; phone:Optional[str]=None
    email:Optional[str]=None; address:Optional[str]=None; notes:Optional[str]=None; is_active:bool=True
class SupplierUpdate(BaseModel):
    name:Optional[str]=Field(default=None,min_length=1); contact_name:Optional[str]=None; phone:Optional[str]=None
    email:Optional[str]=None; address:Optional[str]=None; notes:Optional[str]=None; is_active:Optional[bool]=None
class PurchaseItemIn(BaseModel): ingredient_id:int; quantity:Decimal=Field(gt=0); unit_cost:Decimal=Field(ge=0)
class PurchaseIn(BaseModel): supplier_id:int; items:List[PurchaseItemIn]; notes:Optional[str]=None
class ReceiveItemIn(BaseModel): item_id:int; quantity:Decimal=Field(gt=0)
class ReceiveIn(BaseModel): items:List[ReceiveItemIn]
def ingredient_out(i):
    return {"id":i.id,"name":i.name,"unit":i.unit,"current_stock":qty(i.current_stock),"min_stock":qty(i.min_stock),
    "unit_cost":cost4(i.unit_cost),"supplier_id":i.supplier_id,"supplier_name":i.supplier.name if i.supplier else None,
    "is_active":i.is_active,"low_stock":i.is_low_stock,
    "stock_value":money(Decimal(str(i.current_stock))*Decimal(str(i.unit_cost)))}
def movement_out(m):
    return {"id":m.id,"ingredient_id":m.ingredient_id,"ingredient_name":m.ingredient.name if m.ingredient else None,
    "unit":m.ingredient.unit if m.ingredient else None,"movement_type":m.movement_type,
    "quantity_delta":qty(m.quantity_delta),"quantity_after":qty(m.quantity_after),
    "unit_cost":cost4(m.unit_cost) if m.unit_cost is not None else None,"reason":m.reason,
    "reference_type":m.reference_type,"reference_id":m.reference_id,"created_by":m.created_by,
    "created_at":m.created_at.isoformat() if m.created_at else None}
def supplier_out(s):
    return {"id":s.id,"name":s.name,"contact_name":s.contact_name,"phone":s.phone,"email":s.email,
    "address":s.address,"notes":s.notes,"is_active":s.is_active}
def purchase_out(po):
    return {"id":po.id,"order_number":po.order_number,"supplier_id":po.supplier_id,
    "supplier_name":po.supplier.name if po.supplier else None,"status":po.status,"total":money(po.total),
    "notes":po.notes,"created_at":po.created_at.isoformat() if po.created_at else None,
    "received_at":po.received_at.isoformat() if po.received_at else None,
    "items":[{"id":it.id,"ingredient_id":it.ingredient_id,"ingredient_name":it.ingredient.name if it.ingredient else None,
      "unit":it.ingredient.unit if it.ingredient else None,"quantity_ordered":qty(it.quantity_ordered),
      "quantity_received":qty(it.quantity_received),"unit_cost":cost4(it.unit_cost),"line_total":money(it.line_total)} for it in po.items]}

# --- QR ordering schemas (public payloads never accept prices) ---
class QrSettingsIn(BaseModel):
    qr_ordering_enabled:Optional[bool]=None
    qr_requires_staff_confirmation:Optional[bool]=None
    qr_takeaway_enabled:Optional[bool]=None
    qr_public_base_url:Optional[str]=None
class QrRegenerateIn(BaseModel): expires_in_days:Optional[int]=Field(default=None,ge=1,le=3650)
class PublicOrderItemIn(BaseModel):
    product_id:int; quantity:int; note:Optional[str]=Field(default=None,max_length=300)
class PublicOrderIn(BaseModel):
    token:str; idempotency_key:str=Field(min_length=8,max_length=80)
    customer_name:Optional[str]=Field(default=None,max_length=120)
    note:Optional[str]=Field(default=None,max_length=500)
    items:List[PublicOrderItemIn]

# --- Milestone 4 schemas ---
class CashSessionIn(BaseModel):
    opening_float:Decimal=Field(default=Decimal("0"),ge=0); notes:Optional[str]=None
class CashMovementIn(BaseModel):
    movement_type:str; amount:Decimal=Field(gt=0); reason:str=Field(min_length=1)
class CashCloseIn(BaseModel):
    counted_cash:Decimal=Field(ge=0); notes:Optional[str]=None
class RefundIn(BaseModel):
    amount:Decimal=Field(gt=0); method:str="CASH"; reason:str=Field(min_length=1)
class CustomerIn(BaseModel):
    name:str=Field(min_length=1,max_length=160); phone:Optional[str]=None
    email:Optional[str]=None; address:Optional[str]=None; notes:Optional[str]=None
class CustomerUpdate(BaseModel):
    name:Optional[str]=Field(default=None,min_length=1); phone:Optional[str]=None
    email:Optional[str]=None; address:Optional[str]=None; notes:Optional[str]=None
    is_active:Optional[bool]=None
class LoyaltyIn(BaseModel):
    points_delta:int; reason:str=Field(min_length=1)
class DeliveryZoneIn(BaseModel):
    name:str=Field(min_length=1,max_length=120); fee:Decimal=Field(default=Decimal("0"),ge=0)
    min_order:Decimal=Field(default=Decimal("0"),ge=0)
    estimated_minutes:int=Field(default=30,ge=1,le=600); is_active:bool=True
class DeliveryZoneUpdate(BaseModel):
    name:Optional[str]=Field(default=None,min_length=1); fee:Optional[Decimal]=Field(default=None,ge=0)
    min_order:Optional[Decimal]=Field(default=None,ge=0)
    estimated_minutes:Optional[int]=Field(default=None,ge=1,le=600); is_active:Optional[bool]=None
class DeliveryIn(BaseModel):
    order_id:int; zone_id:Optional[int]=None; address:str=Field(min_length=1)
    phone:Optional[str]=None; customer_id:Optional[int]=None; driver_id:Optional[int]=None
    payment_on_delivery:bool=False; notes:Optional[str]=None
class DeliveryAssignIn(BaseModel): driver_id:int
class DeliveryTransitionIn(BaseModel): to_status:str
class EmployeeIn(BaseModel):
    full_name:str=Field(min_length=1,max_length=160); phone:Optional[str]=None
    email:Optional[str]=None; position:Optional[str]=None; hire_date:Optional[datetime]=None
    base_salary:Decimal=Field(default=Decimal("0"),ge=0)
    username:Optional[str]=None; password:Optional[str]=Field(default=None,min_length=8)
    roles:List[str]=[]
class EmployeeUpdate(BaseModel):
    full_name:Optional[str]=Field(default=None,min_length=1); phone:Optional[str]=None
    email:Optional[str]=None; position:Optional[str]=None; hire_date:Optional[datetime]=None
    base_salary:Optional[Decimal]=Field(default=None,ge=0); is_active:Optional[bool]=None
class EmployeeRolesIn(BaseModel): roles:List[str]
class ShiftIn(BaseModel):
    employee_id:int; starts_at:datetime; ends_at:datetime
    role_label:Optional[str]=None; notes:Optional[str]=None
class AttendanceIn(BaseModel):
    employee_id:int; notes:Optional[str]=None
def _iso(v): return v.isoformat() if v else None
def customer_out(c,orders_count=0,total_spent=Decimal("0")):
    return {"id":c.id,"name":c.name,"phone":c.phone,"email":c.email,"address":c.address,
    "notes":c.notes,"loyalty_points":c.loyalty_points,"orders_count":orders_count,
    "total_spent":money(total_spent),"is_active":c.is_active,"created_at":_iso(c.created_at)}
def zone_out(z):
    return {"id":z.id,"name":z.name,"fee":money(z.fee),"min_order":money(z.min_order),
    "estimated_minutes":z.estimated_minutes,"is_active":z.is_active}
def delivery_out(d,driver_name=None):
    return {"id":d.id,"order_id":d.order_id,
    "order_number":d.order.order_number if d.order else None,
    "order_total":money(d.order.total) if d.order else None,
    "payment_status":d.order.payment_status if d.order else None,
    "customer_id":d.customer_id,"customer_name":(d.customer.name if d.customer else (d.order.customer_name if d.order else None)),
    "zone_id":d.zone_id,"zone_name":d.zone.name if d.zone else None,
    "driver_id":d.driver_id,"driver_name":driver_name,
    "address":d.address,"phone":d.phone,"fee":money(d.fee),"status":d.status,
    "payment_on_delivery":d.payment_on_delivery,"notes":d.notes,
    "created_at":_iso(d.created_at),"assigned_at":_iso(d.assigned_at),
    "picked_up_at":_iso(d.picked_up_at),"delivered_at":_iso(d.delivered_at)}
def employee_out(e):
    return {"id":e.id,"user_id":e.user_id,
    "username":e.user.username if e.user else None,
    "full_name":e.full_name,"phone":e.phone,"email":e.email,"position":e.position,
    "hire_date":_iso(e.hire_date),"base_salary":money(e.base_salary),
    "is_active":e.is_active,"roles":e.user.role_names if e.user else []}
def shift_out(sh):
    return {"id":sh.id,"employee_id":sh.employee_id,
    "employee_name":sh.employee.full_name if sh.employee else None,
    "starts_at":_iso(sh.starts_at),"ends_at":_iso(sh.ends_at),
    "role_label":sh.role_label,"status":sh.status,"notes":sh.notes}
def attendance_out(a):
    worked=None
    if a.clock_out and a.clock_in:
        ci=a.clock_in.replace(tzinfo=None) if a.clock_in.tzinfo else a.clock_in
        co=a.clock_out.replace(tzinfo=None) if a.clock_out.tzinfo else a.clock_out
        worked=int((co-ci).total_seconds()//60)
    return {"id":a.id,"employee_id":a.employee_id,
    "employee_name":a.employee.full_name if a.employee else None,
    "clock_in":_iso(a.clock_in),"clock_out":_iso(a.clock_out),
    "worked_minutes":worked,"notes":a.notes}

# --- Milestone 6 schemas ---
class BackupSettingsIn(BaseModel):
    backup_enabled:Optional[bool]=None
    backup_interval_hours:Optional[int]=Field(default=None,ge=1,le=24*30)
    backup_retention_count:Optional[int]=Field(default=None,ge=1,le=365)
class RestoreIn(BaseModel):
    confirm:bool=False
    confirmation_text:str=""
class NotificationPreferenceIn(BaseModel):
    type:str=Field(min_length=1,max_length=40); enabled:bool

# --- Waiter tasks schemas ---
class TaskAssignIn(BaseModel): waiter_id:int
class TableAssignIn(BaseModel): waiter_id:Optional[int]=None
