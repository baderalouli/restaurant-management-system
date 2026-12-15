"""Shared order creation used by POS and QR ordering (one business logic)."""
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timezone
from fastapi import HTTPException
from app.models import Order, OrderItem, Product
from app.services import audit
from app.services.realtime import queue_event

CENT = Decimal("0.01")


def _q(v):
    return Decimal(v).quantize(CENT, rounding=ROUND_HALF_UP)


def create_order_record(db, *, order_type, items, user_id=None, table=None,
                        table_number=None, waiter_id=None, customer_name=None,
                        discount_percent=Decimal("0"), source="POS", customer_id=None,
                        delivery_fee=Decimal("0"),
                        idempotency_key=None, tracking_token_hash=None,
                        initial_status="DRAFT", max_quantity_per_item=None):
    """Validate items, compute Decimal totals server-side, create order.

    items: list of objects/dicts with product_id, quantity, note.
    Prices always come from the database — client-sent prices are ignored
    because they are never read here. Caller commits.
    """
    if not items:
        raise HTTPException(422, "Order needs items")
    subtotal = Decimal("0"); tax_total = Decimal("0"); lines = []
    for it in items:
        product_id = it["product_id"] if isinstance(it, dict) else it.product_id
        quantity = it["quantity"] if isinstance(it, dict) else it.quantity
        note = it.get("note") if isinstance(it, dict) else getattr(it, "note", None)
        if not isinstance(quantity, int) or quantity <= 0:
            raise HTTPException(422, "quantity must be a positive integer")
        if max_quantity_per_item and quantity > max_quantity_per_item:
            raise HTTPException(422, f"quantity exceeds {max_quantity_per_item} per item")
        p = db.get(Product, product_id)
        if not p or p.deleted_at or not p.is_available:
            raise HTTPException(422, f"Product {product_id} unavailable")
        line = _q(Decimal(str(p.price)) * quantity)
        tax = _q(line * Decimal(str(p.tax_rate)) / Decimal("100"))
        subtotal += line; tax_total += tax
        lines.append((p, quantity, note, line))
    subtotal = _q(subtotal); tax_total = _q(tax_total)
    discount_total = _q((subtotal + tax_total) * Decimal(str(discount_percent)) / Decimal("100"))
    total = _q(subtotal + tax_total - discount_total + Decimal(str(delivery_fee)))
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    count = db.query(Order).filter(Order.order_number.like(f"CMD-{today}-%")).count()
    order = Order(order_number=f"CMD-{today}-{count + 1:04d}", order_type=order_type,
                  table_number=table.name if table else table_number,
                  table_id=table.id if table else None,
                  waiter_id=waiter_id or (table.waiter_id if table else None),
                  customer_name=customer_name, customer_id=customer_id,
                  delivery_fee=delivery_fee, status=initial_status,
                  discount_percent=discount_percent, subtotal=subtotal,
                  tax_total=tax_total, discount_total=discount_total, total=total,
                  created_by=user_id, source=source,
                  idempotency_key=idempotency_key,
                  tracking_token_hash=tracking_token_hash)
    db.add(order); db.flush()
    for p, quantity, note, line in lines:
        db.add(OrderItem(order_id=order.id, product_id=p.id, product_name=p.name,
                         unit_price=p.price, tax_rate=p.tax_rate, quantity=quantity,
                         note=note, line_total=line))
    audit(db, user_id, "order_created", "order", order.id,
          {"order_number": order.order_number, "total": str(total), "source": source})
    if Decimal(str(discount_percent)) > 0:
        audit(db, user_id, "discount_applied", "order", order.id,
              {"discount_percent": str(discount_percent)})
    if table:
        table.status = "OCCUPIED"
    db.flush()
    queue_event(db, "order.created", entity_type="order", entity_id=order.id,
                payload={"order_number": order.order_number,
                         "status": order.status, "source": source,
                         "order_type": order_type,
                         "table_id": order.table_id,
                         "table_number": order.table_number,
                         "total": str(total)})
    return order
