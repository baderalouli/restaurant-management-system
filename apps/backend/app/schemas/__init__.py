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
class ProductUpdate(BaseModel):
    name:Optional[str]=None; category_id:Optional[int]=None; price:Optional[Decimal]=Field(default=None,ge=0)
    tax_rate:Optional[Decimal]=None; is_available:Optional[bool]=None; description:Optional[str]=None
class OrderItemIn(BaseModel): product_id:int; quantity:int; note:Optional[str]=None
class OrderIn(BaseModel):
    order_type:str; table_number:Optional[str]=None; customer_name:Optional[str]=None
    table_id:Optional[int]=None; waiter_id:Optional[int]=None
    discount_percent:Decimal=Decimal("0"); items:List[OrderItemIn]
class TransitionIn(BaseModel): to_status:str; reason:Optional[str]=None
class PaymentIn(BaseModel): method:str; amount:Decimal
def user_out(u): return {"id":u.id,"username":u.username,"full_name":u.full_name,"roles":u.role_names,"permissions":u.permission_names}
def money(v): return str(Decimal(str(v)).quantize(Decimal("0.01")))
def product_out(p): return {"id":p.id,"name":p.name,"category_id":p.category_id,"price":money(p.price),"tax_rate":money(p.tax_rate),"is_available":p.is_available,"description":p.description,"deleted_at":p.deleted_at.isoformat() if p.deleted_at else None}
def order_out(o):
    return {"id":o.id,"order_number":o.order_number,"order_type":o.order_type,"table_number":o.table_number,"customer_name":o.customer_name,
    "status":o.status,"discount_percent":money(o.discount_percent),"subtotal":money(o.subtotal),"tax_total":money(o.tax_total),
    "discount_total":money(o.discount_total),"total":money(o.total),"amount_paid":money(o.amount_paid),"payment_status":o.payment_status,
    "created_at":o.created_at.isoformat() if o.created_at else None,"table_id":getattr(o,"table_id",None),"waiter_id":getattr(o,"waiter_id",None),
    "items":[{"id":i.id,"product_id":i.product_id,"name":i.product_name,"product_name":i.product_name,"quantity":i.quantity,"unit_price":money(i.unit_price),"tax_rate":money(i.tax_rate),"line_total":money(i.line_total),"note":i.note} for i in o.items],
    "payments":[{"id":p.id,"method":p.method,"amount":money(p.amount),"created_at":p.created_at.isoformat() if p.created_at else None} for p in o.payments]}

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
