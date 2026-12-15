from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import Order, Payment
from app.schemas import PaymentIn, order_out, money
from app.core.deps import require_perm, get_current_user
from app.core.config import settings
from app.services import audit
router=APIRouter(prefix="/api/orders",tags=["payments"])
@router.post("/{oid}/payments",status_code=201)
def pay(oid:int,data:PaymentIn,db:Session=Depends(get_db),user=Depends(require_perm("payments.create"))):
    o=db.get(Order,oid)
    if not o: raise HTTPException(404,"Order not found")
    if data.method not in ("CASH","CARD","MIXED"): raise HTTPException(422,"Invalid method")
    if data.amount<=0: raise HTTPException(422,"amount must be > 0")
    # Payment allowed from CONFIRMED onward except CANCELLED/DRAFT; does NOT auto-change order status.
    if o.status in ("DRAFT","CANCELLED"): raise HTTPException(409,f"Cannot pay order in status {o.status}")
    if o.amount_paid+data.amount>Decimal(str(o.total)): raise HTTPException(422,"Overpayment")
    p=Payment(order_id=o.id,method=data.method,amount=data.amount,created_by=user.id); db.add(p); db.flush()
    audit(db,user.id,"payment_created","order",o.id,{"payment_id":p.id,"method":data.method,"amount":str(data.amount)})
    db.commit(); db.refresh(o); return order_out(o)
@router.get("/{oid}/receipt")
def receipt(oid:int,db:Session=Depends(get_db),user=Depends(get_current_user)):
    o=db.get(Order,oid)
    if not o: raise HTTPException(404,"Order not found")
    return {"restaurant":{"name":settings.RESTAURANT_NAME,"currency":settings.CURRENCY},"order_number":o.order_number,
    "created_at":o.created_at.isoformat() if o.created_at else None,"status":o.status,
    "items":[{"name":i.product_name,"quantity":i.quantity,"unit_price":money(i.unit_price),"line_total":money(i.line_total)} for i in o.items],
    "subtotal":money(o.subtotal),"tax_total":money(o.tax_total),"discount_total":money(o.discount_total),"total":money(o.total),
    "amount_paid":money(o.amount_paid),"payment_status":o.payment_status,
    "payments":[{"id":p.id,"method":p.method,"amount":money(p.amount),"created_at":p.created_at.isoformat() if p.created_at else None} for p in o.payments]}
