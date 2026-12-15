from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import Order, Payment
from app.schemas import PaymentIn, RefundIn, order_out, money
from app.core.deps import require_perm, get_current_user
from app.services import audit
from app.services.operations import current_open_session
from app.services.setup import get_restaurant_profile
from app.services.realtime import queue_event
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
    sess=current_open_session(db)
    p=Payment(order_id=o.id,method=data.method,amount=data.amount,created_by=user.id,cash_session_id=sess.id if sess else None); db.add(p); db.flush()
    audit(db,user.id,"payment_created","order",o.id,{"payment_id":p.id,"method":data.method,"amount":str(data.amount)})
    queue_event(db,"order.payment",entity_type="order",entity_id=o.id,payload={"order_number":o.order_number,"payment_status":o.payment_status,"amount":str(data.amount)})
    db.commit(); db.refresh(o); return order_out(o)
@router.get("/{oid}/receipt")
def receipt(oid:int,db:Session=Depends(get_db),user=Depends(get_current_user)):
    o=db.get(Order,oid)
    if not o: raise HTTPException(404,"Order not found")
    profile=get_restaurant_profile(db)
    return {"restaurant":{"name":profile["name"],"currency":profile["currency"],"address":profile["address"],"phone":profile["phone"],"email":profile["email"],"receipt_footer":profile["receipt_footer"]},"order_number":o.order_number,
    "created_at":o.created_at.isoformat() if o.created_at else None,"status":o.status,
    "items":[{"name":i.product_name,"quantity":i.quantity,"unit_price":money(i.unit_price),"line_total":money(i.line_total)} for i in o.items],
    "subtotal":money(o.subtotal),"tax_total":money(o.tax_total),"discount_total":money(o.discount_total),"total":money(o.total),
    "amount_paid":money(o.amount_paid),"payment_status":o.payment_status,
    "payments":[{"id":p.id,"method":p.method,"amount":money(p.amount),"created_at":p.created_at.isoformat() if p.created_at else None} for p in o.payments]}

@router.post("/{oid}/refund",status_code=201)
def refund(oid:int,data:RefundIn,db:Session=Depends(get_db),user=Depends(require_perm("payments.refund"))):
    """Refund = new negative payment row (financial records are never deleted)."""
    o=db.get(Order,oid)
    if not o: raise HTTPException(404,"Order not found")
    if data.method not in ("CASH","CARD"): raise HTTPException(422,"Invalid refund method")
    if o.amount_paid<=0: raise HTTPException(409,"Nothing paid to refund")
    if data.amount>o.amount_paid: raise HTTPException(422,"Refund exceeds amount paid")
    sess=current_open_session(db)
    p=Payment(order_id=o.id,method=data.method,amount=-data.amount,created_by=user.id,
              cash_session_id=sess.id if sess else None,reason=data.reason)
    db.add(p); db.flush()
    audit(db,user.id,"payment_refunded","order",o.id,{"payment_id":p.id,"method":data.method,"amount":str(data.amount),"reason":data.reason})
    queue_event(db,"order.payment",entity_type="order",entity_id=o.id,payload={"order_number":o.order_number,"payment_status":o.payment_status,"amount":str(-data.amount)})
    db.commit(); db.refresh(o); return order_out(o)
