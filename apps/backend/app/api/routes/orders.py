from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import Order, OrderItem, Product, RestaurantTable, User
from app.schemas import OrderIn, OrderItemIn, TransitionIn, TransferTableIn, MergeIn, SplitIn, order_out
from app.core.deps import get_current_user, require_perm
from app.services import audit, recalc_order, refresh_table_status
from app.services.inventory import deduct_for_order, InsufficientStock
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
    table=None
    if data.table_id is not None:
        table=db.get(RestaurantTable,data.table_id)
        if not table or table.deleted_at: raise HTTPException(422,"Invalid table_id")
        if table.status=="OUT_OF_SERVICE": raise HTTPException(409,"Table out of service")
    if data.waiter_id is not None and not db.get(User,data.waiter_id):
        raise HTTPException(422,"Invalid waiter_id")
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
    order=Order(order_number=f"CMD-{today}-{count+1:04d}",order_type=data.order_type,
      table_number=table.name if table else data.table_number,table_id=data.table_id,
      waiter_id=data.waiter_id or (table.waiter_id if table else None),
      customer_name=data.customer_name,status="DRAFT",discount_percent=data.discount_percent,subtotal=subtotal,
      tax_total=tax_total,discount_total=discount_total,total=total,created_by=user.id)
    db.add(order); db.flush()
    for p,it,line in lines:
        db.add(OrderItem(order_id=order.id,product_id=p.id,product_name=p.name,unit_price=p.price,tax_rate=p.tax_rate,quantity=it.quantity,note=it.note,line_total=line))
    audit(db,user.id,"order_created","order",order.id,{"order_number":order.order_number,"total":str(total)})
    if data.discount_percent>0: audit(db,user.id,"discount_applied","order",order.id,{"discount_percent":str(data.discount_percent)})
    if table: table.status="OCCUPIED"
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
    if to=="COMPLETED":
        allow_negative=False
        if data.stock_override:
            if "inventory.override" not in perms: raise HTTPException(403,"Missing permission inventory.override")
            allow_negative=True
        try:
            movements=deduct_for_order(db,o,user_id=user.id,allow_negative=allow_negative)
        except InsufficientStock as e:
            db.rollback()
            raise HTTPException(409,{"message":"Insufficient stock to complete order","shortages":e.shortages})
        if movements:
            audit(db,user.id,"stock_deducted","order",o.id,{"movements":len(movements),"override":allow_negative})
    o.status=to
    if to=="CANCELLED":
        o.cancel_reason=data.reason; audit(db,user.id,"order_cancelled","order",o.id,{"reason":data.reason})
    else: audit(db,user.id,"order_transition","order",o.id,{"to_status":to})
    db.flush()
    if to in ("COMPLETED","CANCELLED"): refresh_table_status(db,o.table_id)
    db.commit(); db.refresh(o); return order_out(o)


def _get_order(db,oid):
    o=db.get(Order,oid)
    if not o: raise HTTPException(404,"Order not found")
    return o

@router.post("/{oid}/items",status_code=201)
def add_item(oid:int,data:OrderItemIn,db:Session=Depends(get_db),user=Depends(require_perm("orders.manage"))):
    o=_get_order(db,oid)
    if o.status not in ("DRAFT","CONFIRMED"): raise HTTPException(409,f"Cannot add items to {o.status} order")
    if data.quantity<=0: raise HTTPException(422,"quantity must be > 0")
    p=db.get(Product,data.product_id)
    if not p or p.deleted_at or not p.is_available: raise HTTPException(422,f"Product {data.product_id} unavailable")
    line=q(Decimal(str(p.price))*data.quantity)
    db.add(OrderItem(order_id=o.id,product_id=p.id,product_name=p.name,unit_price=p.price,
                     tax_rate=p.tax_rate,quantity=data.quantity,note=data.note,line_total=line))
    db.flush(); db.refresh(o); recalc_order(o)
    audit(db,user.id,"order_item_added","order",o.id,{"product":p.name,"quantity":data.quantity})
    db.commit(); db.refresh(o); return order_out(o)

@router.post("/{oid}/transfer-table")
def transfer_table(oid:int,data:TransferTableIn,db:Session=Depends(get_db),user=Depends(require_perm("orders.manage"))):
    o=_get_order(db,oid)
    if o.status in ("COMPLETED","CANCELLED"): raise HTTPException(409,"Order is closed")
    table=db.get(RestaurantTable,data.table_id)
    if not table or table.deleted_at: raise HTTPException(422,"Invalid table_id")
    if table.status=="OUT_OF_SERVICE": raise HTTPException(409,"Table out of service")
    old_table_id=o.table_id
    o.table_id=table.id; o.table_number=table.name; o.order_type="DINE_IN"
    if table.waiter_id: o.waiter_id=table.waiter_id
    table.status="OCCUPIED"; db.flush(); refresh_table_status(db,old_table_id)
    audit(db,user.id,"order_transferred","order",o.id,{"from_table":old_table_id,"to_table":table.id})
    db.commit(); db.refresh(o); return order_out(o)

@router.post("/{oid}/merge")
def merge_orders(oid:int,data:MergeIn,db:Session=Depends(get_db),user=Depends(require_perm("orders.manage"))):
    target=_get_order(db,oid); source=_get_order(db,data.source_order_id)
    if target.id==source.id: raise HTTPException(422,"Cannot merge an order into itself")
    for o in (target,source):
        if o.status in ("COMPLETED","CANCELLED"): raise HTTPException(409,f"Order {o.id} is closed")
    if source.amount_paid>0: raise HTTPException(409,"Source order already has payments; cannot merge")
    for item in list(source.items): item.order_id=target.id
    db.flush(); db.refresh(target); recalc_order(target)
    source.status="CANCELLED"; source.cancel_reason=f"Fusionnée dans {target.order_number}"
    db.flush(); refresh_table_status(db,source.table_id)
    audit(db,user.id,"orders_merged","order",target.id,{"source_order_id":source.id})
    db.commit(); db.refresh(target); return order_out(target)

@router.post("/{oid}/split",status_code=201)
def split_order(oid:int,data:SplitIn,db:Session=Depends(get_db),user=Depends(require_perm("orders.manage"))):
    o=_get_order(db,oid)
    if o.status in ("COMPLETED","CANCELLED"): raise HTTPException(409,"Order is closed")
    if o.amount_paid>0: raise HTTPException(409,"Order already has payments; cannot split")
    if not data.item_ids: raise HTTPException(422,"item_ids required")
    items=[i for i in o.items if i.id in set(data.item_ids)]
    if len(items)!=len(set(data.item_ids)): raise HTTPException(422,"Some items do not belong to this order")
    if len(items)==len(o.items): raise HTTPException(422,"Cannot split all items")
    today=datetime.now(timezone.utc).strftime("%Y%m%d")
    count=db.query(Order).filter(Order.order_number.like(f"CMD-{today}-%")).count()
    new=Order(order_number=f"CMD-{today}-{count+1:04d}",order_type=o.order_type,table_id=o.table_id,
              table_number=o.table_number,waiter_id=o.waiter_id,customer_name=o.customer_name,
              status=o.status,discount_percent=Decimal("0"),subtotal=Decimal("0"),tax_total=Decimal("0"),
              discount_total=Decimal("0"),total=Decimal("0"),created_by=user.id)
    db.add(new); db.flush()
    for item in items: item.order_id=new.id
    db.flush(); db.refresh(o); db.refresh(new); recalc_order(o); recalc_order(new)
    audit(db,user.id,"order_split","order",o.id,{"new_order_id":new.id,"item_ids":data.item_ids})
    db.commit(); db.refresh(new); return order_out(new)
