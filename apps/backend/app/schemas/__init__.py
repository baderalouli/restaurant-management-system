from decimal import Decimal
from pydantic import BaseModel, Field
from typing import Optional, List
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
    "created_at":o.created_at.isoformat() if o.created_at else None,
    "items":[{"id":i.id,"product_id":i.product_id,"name":i.product_name,"product_name":i.product_name,"quantity":i.quantity,"unit_price":money(i.unit_price),"tax_rate":money(i.tax_rate),"line_total":money(i.line_total),"note":i.note} for i in o.items],
    "payments":[{"id":p.id,"method":p.method,"amount":money(p.amount),"created_at":p.created_at.isoformat() if p.created_at else None} for p in o.payments]}
