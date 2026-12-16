from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import Order, OrderItem, Product, RestaurantTable, User, Customer
from app.schemas import OrderIn, OrderItemIn, TransitionIn, TransferTableIn, MergeIn, SplitIn, order_out
from app.core.deps import get_current_user, require_perm
from app.services import audit, recalc_order, refresh_table_status
from app.services.inventory import deduct_for_order, InsufficientStock
from app.services.orders import create_order_record
from app.services.operations import earn_loyalty_for_order
from app.services.notifications import notify_order_ready
from app.services.realtime import queue_event
router=APIRouter(prefix="/api/orders",tags=["orders"])
CENT=Decimal("0.01")
def q(v): return Decimal(v).quantize(CENT,rounding=ROUND_HALF_UP)
TRANSITIONS={"DRAFT":{"CONFIRMED","CANCELLED"},"CONFIRMED":{"SENT_TO_KITCHEN","CANCELLED"},
"SENT_TO_KITCHEN":{"PREPARING","CANCELLED"},"PREPARING":{"READY"},"READY":{"SERVED"},"SERVED":{"COMPLETED"},
"COMPLETED":set(),"CANCELLED":set()}
@router.post("",status_code=201)
def create_order(data:OrderIn,db:Session=Depends(get_db),user=Depends(require_perm("orders.create"))):
    # Offline POS replay safety: a retried submission with the same
    # idempotency key returns the original order, never a duplicate.
    if data.idempotency_key:
        existing=db.query(Order).filter_by(idempotency_key=data.idempotency_key).first()
        if existing: return order_out(existing)
    if data.order_type not in ("DINE_IN","TAKEAWAY","DELIVERY"): raise HTTPException(422,"Invalid order_type")
    if not data.items: raise HTTPException(422,"Order needs items")
    if data.discount_percent<0 or data.discount_percent>100: raise HTTPException(422,"discount_percent 0-100")
    if data.discount_percent>0 and "orders.discount" not in user.permission_names: raise HTTPException(403,"Missing permission orders.discount")
    table=None
    if data.table_id is not None:
        table=db.get(RestaurantTable,data.table_id)
        if not table or table.deleted_at: raise HTTPException(422,"Invalid table_id")
        if table.status=="OUT_OF_SERVICE": raise HTTPException(409,"Table out of service")
    # Waiter-created orders belong to that waiter: default waiter_id to
    # self (overriding the table waiter), and a waiter may not assign
    # the order to someone else without tasks.manage.
    waiter_id=data.waiter_id
    if "WAITER" in user.role_names:
        if waiter_id is not None and waiter_id!=user.id and "tasks.manage" not in user.permission_names:
            raise HTTPException(403,"Waiter cannot assign an order to another waiter")
        if waiter_id is None: waiter_id=user.id
    if waiter_id is not None and not db.get(User,waiter_id):
        raise HTTPException(422,"Invalid waiter_id")
    customer_name=data.customer_name
    if data.customer_id is not None:
        cust=db.get(Customer,data.customer_id)
        if not cust or cust.deleted_at: raise HTTPException(422,"Invalid customer_id")
        customer_name=customer_name or cust.name
    order=create_order_record(db,order_type=data.order_type,items=data.items,user_id=user.id,
      table=table,table_number=data.table_number,waiter_id=waiter_id,
      customer_name=customer_name,customer_id=data.customer_id,discount_percent=data.discount_percent,source="POS",idempotency_key=data.idempotency_key or None)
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
        earn_loyalty_for_order(db,o,user_id=user.id)
    o.status=to
    if to=="CANCELLED":
        o.cancel_reason=data.reason; audit(db,user.id,"order_cancelled","order",o.id,{"reason":data.reason})
    else: audit(db,user.id,"order_transition","order",o.id,{"to_status":to})
    if to=="READY": notify_order_ready(db,o)
    queue_event(db,"order.status_changed",entity_type="order",entity_id=o.id,
                payload={"order_number":o.order_number,"status":to,
                         "table_id":o.table_id,"table_number":o.table_number})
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
    queue_event(db,"order.updated",entity_type="order",entity_id=o.id,payload={"order_number":o.order_number,"status":o.status})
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
    queue_event(db,"order.updated",entity_type="order",entity_id=o.id,payload={"order_number":o.order_number,"status":o.status,"table_id":o.table_id})
    queue_event(db,"table.changed",entity_type="restaurant_table",entity_id=table.id,payload={"status":table.status})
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
    queue_event(db,"order.updated",entity_type="order",entity_id=target.id,payload={"order_number":target.order_number,"status":target.status})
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
              table_number=o.table_number,waiter_id=o.waiter_id,customer_name=o.customer_name,customer_id=o.customer_id,
              status=o.status,discount_percent=Decimal("0"),subtotal=Decimal("0"),tax_total=Decimal("0"),
              discount_total=Decimal("0"),total=Decimal("0"),created_by=user.id)
    db.add(new); db.flush()
    for item in items: item.order_id=new.id
    db.flush(); db.refresh(o); db.refresh(new); recalc_order(o); recalc_order(new)
    audit(db,user.id,"order_split","order",o.id,{"new_order_id":new.id,"item_ids":data.item_ids})
    queue_event(db,"order.updated",entity_type="order",entity_id=o.id,payload={"order_number":o.order_number,"status":o.status})
    db.commit(); db.refresh(new); return order_out(new)
