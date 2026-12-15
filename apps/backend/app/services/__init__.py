from app.models import AuditLog
def audit(db,user_id,action,entity,entity_id=None,metadata=None):
    db.add(AuditLog(user_id=user_id,action=action,entity=entity,entity_id=str(entity_id) if entity_id is not None else None,audit_metadata=metadata or {}))

from decimal import Decimal, ROUND_HALF_UP
CENT=Decimal("0.01")
def _q(v): return Decimal(str(v)).quantize(CENT,rounding=ROUND_HALF_UP)
def recalc_order(order):
    """Recompute totals from items + discount_percent (same policy as order creation)."""
    subtotal=sum((Decimal(str(i.line_total)) for i in order.items),Decimal("0"))
    tax=sum((_q(Decimal(str(i.line_total))*Decimal(str(i.tax_rate))/Decimal("100")) for i in order.items),Decimal("0"))
    order.subtotal=_q(subtotal); order.tax_total=_q(tax)
    order.discount_total=_q((order.subtotal+order.tax_total)*Decimal(str(order.discount_percent))/Decimal("100"))
    order.total=_q(order.subtotal+order.tax_total-order.discount_total+Decimal(str(getattr(order,"delivery_fee",0) or 0)))
    return order
def refresh_table_status(db,table_id):
    """Free a table when it has no active (non-terminal) order; never overrides OUT_OF_SERVICE."""
    from app.models import Order, RestaurantTable
    if not table_id: return
    t=db.get(RestaurantTable,table_id)
    if not t or t.status=="OUT_OF_SERVICE": return
    active=db.query(Order).filter(Order.table_id==table_id,Order.status.notin_(["COMPLETED","CANCELLED"])).count()
    if active: t.status="OCCUPIED"
    elif t.status in ("OCCUPIED","BILL_REQUESTED"): t.status="FREE"
