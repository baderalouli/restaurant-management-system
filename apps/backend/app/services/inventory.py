"""Inventory service: transactional stock movements, recipe cost, order deduction.

All quantities/costs are Decimal. Stock is only ever changed through
apply_movement(), which writes a ledger row in the same transaction.
"""
from decimal import Decimal, ROUND_HALF_UP
from app.models import Ingredient, RecipeItem, StockMovement
from app.core.config import settings

Q3 = Decimal("0.001")
CENT = Decimal("0.01")


def q3(v):
    return Decimal(str(v)).quantize(Q3, rounding=ROUND_HALF_UP)


def money_q(v):
    return Decimal(str(v)).quantize(CENT, rounding=ROUND_HALF_UP)


class InsufficientStock(Exception):
    def __init__(self, shortages):
        self.shortages = shortages  # list of dicts
        super().__init__("Insufficient stock")


def apply_movement(db, ingredient, movement_type, delta, user_id=None, reason=None,
                   unit_cost=None, reference_type=None, reference_id=None,
                   allow_negative=False):
    """Apply a signed delta, write ledger row. Caller commits/rolls back.

    Raises InsufficientStock if the result would be negative and neither the
    global ALLOW_NEGATIVE_STOCK setting nor an explicit override allows it.
    """
    delta = q3(delta)
    new_stock = q3(Decimal(str(ingredient.current_stock)) + delta)
    if new_stock < 0 and not (allow_negative or settings.ALLOW_NEGATIVE_STOCK):
        raise InsufficientStock([{
            "ingredient_id": ingredient.id, "ingredient_name": ingredient.name,
            "unit": ingredient.unit, "available": str(q3(ingredient.current_stock)),
            "required": str(q3(-delta)),
        }])
    before_stock = Decimal(str(ingredient.current_stock))
    ingredient.current_stock = new_stock
    mv = StockMovement(
        ingredient_id=ingredient.id, movement_type=movement_type,
        quantity_delta=delta, quantity_after=new_stock,
        unit_cost=unit_cost if unit_cost is not None else ingredient.unit_cost,
        reason=reason, reference_type=reference_type, reference_id=reference_id,
        created_by=user_id)
    db.add(mv)
    db.flush()
    # Milestone 6: low-stock notification on downward crossing + live event.
    # Imported here to avoid a module cycle at import time.
    from app.services.notifications import maybe_notify_low_stock_crossing
    from app.services.realtime import queue_event
    maybe_notify_low_stock_crossing(db, ingredient, before_stock, new_stock)
    queue_event(db, "inventory.changed", entity_type="ingredient",
                entity_id=ingredient.id,
                payload={"ingredient_name": ingredient.name,
                         "current_stock": str(new_stock),
                         "min_stock": str(ingredient.min_stock),
                         "low_stock": bool(ingredient.is_low_stock)},
                target_roles=["OWNER", "MANAGER", "INVENTORY_MANAGER",
                              "KITCHEN"])
    return mv


def recipe_items(db, product_id):
    return (db.query(RecipeItem).filter(RecipeItem.product_id == product_id)
            .order_by(RecipeItem.id).all())


def recipe_cost(db, product):
    """Cost of one product unit from its recipe (incl. waste %), Decimal MAD."""
    total = Decimal("0")
    lines = []
    for ri in recipe_items(db, product.id):
        ing = ri.ingredient
        effective_qty = q3(Decimal(str(ri.quantity)) *
                           (Decimal("1") + Decimal(str(ri.waste_percent)) / Decimal("100")))
        line_cost = money_q(effective_qty * Decimal(str(ing.unit_cost)))
        total += line_cost
        lines.append({
            "id": ri.id, "ingredient_id": ing.id, "ingredient_name": ing.name,
            "unit": ing.unit, "quantity": str(q3(ri.quantity)),
            "waste_percent": str(Decimal(str(ri.waste_percent)).quantize(CENT)),
            "effective_quantity": str(effective_qty),
            "unit_cost": str(Decimal(str(ing.unit_cost)).quantize(Decimal("0.0001"))),
            "line_cost": str(line_cost),
            "current_stock": str(q3(ing.current_stock)),
        })
    total = money_q(total)
    price = Decimal(str(product.price))
    margin = money_q(price - total)
    margin_percent = (money_q(margin / price * Decimal("100")) if price > 0
                      else Decimal("0.00"))
    return {"product_id": product.id, "product_name": product.name,
            "price": str(money_q(price)), "recipe_cost": str(total),
            "margin": str(margin), "margin_percent": str(margin_percent),
            "items": lines}


def required_for_order(db, order):
    """Aggregate ingredient quantities needed for an order (recipe x qty x waste)."""
    required = {}
    for item in order.items:
        if not item.product_id:
            continue
        for ri in recipe_items(db, item.product_id):
            eff = (Decimal(str(ri.quantity)) *
                   (Decimal("1") + Decimal(str(ri.waste_percent)) / Decimal("100")) *
                   Decimal(item.quantity))
            required[ri.ingredient_id] = required.get(ri.ingredient_id, Decimal("0")) + eff
    return {k: q3(v) for k, v in required.items()}


def deduct_for_order(db, order, user_id=None, allow_negative=False):
    """Deduct recipe ingredients for a completed order, atomically.

    Idempotent: if deduction movements already exist for this order, does
    nothing and returns []. Raises InsufficientStock (nothing applied yet,
    because all shortages are checked before any movement) when stock is
    insufficient and no override is given. Caller commits.
    """
    existing = (db.query(StockMovement)
                .filter(StockMovement.reference_type == "order",
                        StockMovement.reference_id == order.id,
                        StockMovement.movement_type == "ORDER_DEDUCTION").count())
    if existing:
        return []
    required = required_for_order(db, order)
    ingredients = {}
    shortages = []
    for ing_id, qty_needed in required.items():
        ing = db.get(Ingredient, ing_id)
        if ing is None:
            continue
        ingredients[ing_id] = ing
        if (Decimal(str(ing.current_stock)) < qty_needed
                and not (allow_negative or settings.ALLOW_NEGATIVE_STOCK)):
            shortages.append({
                "ingredient_id": ing.id, "ingredient_name": ing.name,
                "unit": ing.unit, "available": str(q3(ing.current_stock)),
                "required": str(qty_needed)})
    if shortages:
        raise InsufficientStock(shortages)
    movements = []
    for ing_id, qty_needed in required.items():
        ing = ingredients.get(ing_id)
        if ing is None or qty_needed == 0:
            continue
        movements.append(apply_movement(
            db, ing, "ORDER_DEDUCTION", -qty_needed, user_id=user_id,
            reason=f"Déduction commande {order.order_number}",
            reference_type="order", reference_id=order.id,
            allow_negative=allow_negative))
    return movements
