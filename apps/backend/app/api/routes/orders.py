from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import Order, OrderItem, Product
from app.schemas import OrderIn, TransitionIn, order_out
from app.core.deps import get_current_user, require_perm
from app.services import audit
router=APIRouter(prefix="/api/orders",tags=["orders"])
CENT=Decimal("0.01")
def q(v): return Decimal(v).quantize(CENT,rounding=ROUND_HALF_UP)
TRANSITIONS={"DRAFT":{"CONFIRMED","CANCELLED"},"CONFIRMED":{"SENT_TO_KITCHEN","CANCELLED"},
"SENT_TO_KITCHEN":{"PREPARING","CANCELLED"},"PREPARING":{"READY"},"READY":{"SERVED"},"SERVED":{"COMPLETED"},
"COMPLETED":set(),"CANCELLED":set()}
@router.post("",status_code=201)
def create_order(data:OrderIn,db:Session=Depends(get_db),user=Depends(require_perm("orders.create"))):
    if data.order_type not in ("DINE_IN","TAKEAWAY","DELIVERY"): raise HTTPException(422,"Invalid order_type")
    if not data.items: raise HTTPException(422,"Order needs items")
    if data.discount_percent<0 or data.discount_percent>100: raise HTTPException(422,"discount_percent 0-100")
    if data.discount_percent>0 and "orders.discount" not in user.permission_names: raise HTTPException(403,"Missing permission orders.discount")
    subtotal=Decimal("0"); tax_total=Decimal("0"); lines=[]
    for it in data.items:
        if it.quantity<=0: raise HTTPException(422,"quantity must be > 0")
        p=db.get(Product,it.product_id)
        if not p or p.deleted_at or not p.is_available: raise HTTPException(422,f"Product {it.product_id} unavailable")
        line=q(Decimal(str(p.price))*it.quantity); tax=q(line*Decimal(str(p.tax_rate))/Decimal("100"))
        subtotal+=line; tax_total+=tax; lines.append((p,it,line))
    subtotal=q(subtotal); tax_total=q(tax_total)
    discount_total=q((subtotal+tax_total)*data.discount_percent/Decimal("100"))
    total=q(subtotal+tax_total-discount_total)
    today=datetime.now(timezone.utc).strftime("%Y%m%d")
    count=db.query(Order).filter(Order.order_number.like(f"CMD-{today}-%")).count()
    order=Order(order_number=f"CMD-{today}-{count+1:04d}",order_type=data.order_type,table_number=data.table_number,
      customer_name=data.customer_name,status="DRAFT",discount_percent=data.discount_percent,subtotal=subtotal,
      tax_total=tax_total,discount_total=discount_total,total=total,created_by=user.id)
    db.add(order); db.flush()
    for p,it,line in lines:
        db.add(OrderItem(order_id=order.id,product_id=p.id,product_name=p.name,unit_price=p.price,tax_rate=p.tax_rate,quantity=it.quantity,note=it.note,line_total=line))
    audit(db,user.id,"order_created","order",order.id,{"order_number":order.order_number,"total":str(total)})
    if data.discount_percent>0: audit(db,user.id,"discount_applied","order",order.id,{"discount_percent":str(data.discount_percent)})
    db.commit(); db.refresh(order); return order_out(order)
@router.get("")
def list_orders(status:str|None=None,db:Session=Depends(get_db),user=Depends(require_perm("orders.view"))):
    qy=db.query(Order)
    if status: qy=qy.filter(Order.status==status)
    return [order_out(o) for o in qy.order_by(Order.id.desc()).all()]
@router.get("/{oid}")
def get_order(oid:int,db:Session=Depends(get_db),user=Depends(require_perm("orders.view"))):
    o=db.get(Order,oid)
    if not o: raise HTTPException(404,"Order not found")
    return order_out(o)
@router.post("/{oid}/transition")
def transition(oid:int,data:TransitionIn,db:Session=Depends(get_db),user=Depends(get_current_user)):
    o=db.get(Order,oid)
    if not o: raise HTTPException(404,"Order not found")
    to=data.to_status
    if to not in TRANSITIONS.get(o.status,set()): raise HTTPException(409,f"Invalid transition {o.status} -> {to}")
    perms=user.permission_names
    if to=="CANCELLED":
        if "orders.cancel" not in perms: raise HTTPException(403,"Missing permission orders.cancel")
        if not data.reason: raise HTTPException(422,"reason required for cancellation")
    elif to in ("PREPARING","READY"):
        if not ("kitchen.update" in perms or "orders.manage" in perms): raise HTTPException(403,"Missing kitchen.update/orders.manage")
    else:
        if not ("orders.manage" in perms or "kitchen.update" in perms): raise HTTPException(403,"Missing orders.manage")
    o.status=to
    if to=="CANCELLED":
        o.cancel_reason=data.reason; audit(db,user.id,"order_cancelled","order",o.id,{"reason":data.reason})
    else: audit(db,user.id,"order_transition","order",o.id,{"to_status":to})
    db.commit(); db.refresh(o); return order_out(o)
