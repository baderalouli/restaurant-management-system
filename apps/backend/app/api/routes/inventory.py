"""Milestone 3 routes: ingredients/stock, recipes, suppliers, purchase orders."""
from decimal import Decimal
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import (Ingredient, StockMovement, RecipeItem, Supplier,
                        PurchaseOrder, PurchaseOrderItem, Product)
from app.schemas import (IngredientIn, IngredientUpdate, StockMovementIn, RecipeIn,
                         SupplierIn, SupplierUpdate, PurchaseIn, ReceiveIn,
                         ingredient_out, movement_out, supplier_out, purchase_out,
                         money, UNITS)
from app.core.deps import require_perm
from app.services import audit
from app.services.inventory import (apply_movement, deduct_for_order, recipe_cost,
                                    InsufficientStock, q3, money_q)

router = APIRouter(prefix="/api", tags=["inventory"])


def _ingredient(db, iid):
    ing = db.get(Ingredient, iid)
    if not ing or ing.deleted_at:
        raise HTTPException(404, "Ingredient not found")
    return ing


# ---------- Ingredients & stock ----------
@router.get("/inventory/ingredients")
def list_ingredients(low_stock: bool = False, search: str | None = None,
                     db: Session = Depends(get_db),
                     user=Depends(require_perm("inventory.view"))):
    q = db.query(Ingredient).filter(Ingredient.deleted_at.is_(None))
    if search:
        q = q.filter(Ingredient.name.ilike(f"%{search}%"))
    rows = q.order_by(Ingredient.name).all()
    if low_stock:
        rows = [r for r in rows if r.is_low_stock]
    return [ingredient_out(r) for r in rows]


@router.post("/inventory/ingredients", status_code=201)
def create_ingredient(data: IngredientIn, db: Session = Depends(get_db),
                      user=Depends(require_perm("inventory.manage"))):
    if data.unit not in UNITS:
        raise HTTPException(422, f"unit must be one of {UNITS}")
    if db.query(Ingredient).filter_by(name=data.name).first():
        raise HTTPException(409, "Ingredient name already exists")
    if data.supplier_id is not None:
        sup = db.get(Supplier, data.supplier_id)
        if not sup or sup.deleted_at:
            raise HTTPException(422, "Invalid supplier_id")
    ing = Ingredient(name=data.name, unit=data.unit, current_stock=Decimal("0"),
                     min_stock=data.min_stock, unit_cost=data.unit_cost,
                     supplier_id=data.supplier_id, is_active=data.is_active)
    db.add(ing); db.flush()
    if data.initial_stock > 0:
        apply_movement(db, ing, "IN", data.initial_stock, user_id=user.id,
                       reason="Stock initial")
    audit(db, user.id, "ingredient_created", "ingredient", ing.id, {"name": ing.name})
    db.commit(); db.refresh(ing)
    return ingredient_out(ing)


@router.get("/inventory/ingredients/{iid}")
def get_ingredient(iid: int, db: Session = Depends(get_db),
                   user=Depends(require_perm("inventory.view"))):
    return ingredient_out(_ingredient(db, iid))


@router.put("/inventory/ingredients/{iid}")
def update_ingredient(iid: int, data: IngredientUpdate, db: Session = Depends(get_db),
                      user=Depends(require_perm("inventory.manage"))):
    ing = _ingredient(db, iid)
    fields = data.model_dump(exclude_unset=True)
    if "unit" in fields and fields["unit"] != ing.unit:
        if fields["unit"] not in UNITS:
            raise HTTPException(422, f"unit must be one of {UNITS}")
        if db.query(StockMovement).filter_by(ingredient_id=ing.id).count():
            raise HTTPException(409, "Cannot change unit after stock movements exist")
    if "name" in fields and fields["name"] != ing.name:
        if db.query(Ingredient).filter_by(name=fields["name"]).first():
            raise HTTPException(409, "Ingredient name already exists")
    if fields.get("supplier_id") is not None:
        sup = db.get(Supplier, fields["supplier_id"])
        if not sup or sup.deleted_at:
            raise HTTPException(422, "Invalid supplier_id")
    for k, v in fields.items():
        setattr(ing, k, v)
    audit(db, user.id, "ingredient_updated", "ingredient", ing.id, {})
    db.commit(); db.refresh(ing)
    return ingredient_out(ing)


@router.delete("/inventory/ingredients/{iid}")
def delete_ingredient(iid: int, db: Session = Depends(get_db),
                      user=Depends(require_perm("inventory.manage"))):
    ing = _ingredient(db, iid)
    if db.query(RecipeItem).filter_by(ingredient_id=ing.id).count():
        raise HTTPException(409, "Ingredient used in a recipe; remove it from recipes first")
    ing.is_active = False
    ing.deleted_at = datetime.now(timezone.utc)
    audit(db, user.id, "ingredient_deleted", "ingredient", ing.id, {})
    db.commit()
    return {"ok": True}


@router.post("/inventory/ingredients/{iid}/movements", status_code=201)
def create_movement(iid: int, data: StockMovementIn, db: Session = Depends(get_db),
                    user=Depends(require_perm("inventory.adjust"))):
    ing = _ingredient(db, iid)
    if data.movement_type not in ("IN", "OUT", "ADJUSTMENT", "WASTE"):
        raise HTTPException(422, "movement_type must be IN, OUT, ADJUSTMENT or WASTE")
    if data.movement_type == "ADJUSTMENT":
        if data.quantity == 0:
            raise HTTPException(422, "adjustment quantity must be non-zero (signed)")
        delta = data.quantity
    else:
        if data.quantity <= 0:
            raise HTTPException(422, "quantity must be > 0")
        delta = data.quantity if data.movement_type == "IN" else -data.quantity
    allow_negative = False
    if data.allow_negative:
        if "inventory.override" not in user.permission_names:
            raise HTTPException(403, "Missing permission inventory.override")
        allow_negative = True
    try:
        mv = apply_movement(db, ing, data.movement_type, delta, user_id=user.id,
                            reason=data.reason, unit_cost=data.unit_cost,
                            allow_negative=allow_negative)
    except InsufficientStock as e:
        db.rollback()
        raise HTTPException(409, {"message": "Insufficient stock", "shortages": e.shortages})
    if data.movement_type == "IN" and data.unit_cost is not None:
        ing.unit_cost = data.unit_cost
    audit(db, user.id, "stock_movement", "ingredient", ing.id,
          {"type": data.movement_type, "delta": str(q3(delta)), "reason": data.reason,
           "override": allow_negative})
    db.commit(); db.refresh(mv)
    return movement_out(mv)


@router.get("/inventory/ingredients/{iid}/movements")
def ingredient_movements(iid: int, limit: int = 100, db: Session = Depends(get_db),
                         user=Depends(require_perm("inventory.view"))):
    _ingredient(db, iid)
    rows = (db.query(StockMovement).filter_by(ingredient_id=iid)
            .order_by(StockMovement.id.desc()).limit(min(limit, 500)).all())
    return [movement_out(m) for m in rows]


@router.get("/inventory/movements")
def list_movements(limit: int = 100, db: Session = Depends(get_db),
                   user=Depends(require_perm("inventory.view"))):
    rows = (db.query(StockMovement).order_by(StockMovement.id.desc())
            .limit(min(limit, 500)).all())
    return [movement_out(m) for m in rows]


@router.get("/inventory/alerts")
def low_stock_alerts(db: Session = Depends(get_db),
                     user=Depends(require_perm("inventory.view"))):
    rows = [r for r in db.query(Ingredient).filter(Ingredient.deleted_at.is_(None),
                                                   Ingredient.is_active.is_(True)).all()
            if r.is_low_stock]
    return {"count": len(rows), "items": [ingredient_out(r) for r in rows]}


@router.get("/inventory/valuation")
def valuation(db: Session = Depends(get_db),
              user=Depends(require_perm("inventory.view"))):
    rows = db.query(Ingredient).filter(Ingredient.deleted_at.is_(None)).all()
    total = sum((Decimal(str(r.current_stock)) * Decimal(str(r.unit_cost))
                 for r in rows), Decimal("0"))
    return {"total_value": money(total), "currency": "MAD",
            "items": [ingredient_out(r) for r in rows]}


@router.get("/inventory/consumption")
def consumption(db: Session = Depends(get_db),
                user=Depends(require_perm("inventory.view"))):
    """Theoretical (recipe deductions) vs actual outflows, per ingredient."""
    out = []
    for ing in db.query(Ingredient).filter(Ingredient.deleted_at.is_(None)).all():
        def total(types):
            v = (db.query(func.coalesce(func.sum(StockMovement.quantity_delta), 0))
                 .filter(StockMovement.ingredient_id == ing.id,
                         StockMovement.movement_type.in_(types)).scalar())
            return q3(abs(Decimal(str(v or 0))))
        out.append({"ingredient_id": ing.id, "ingredient_name": ing.name,
                    "unit": ing.unit, "current_stock": str(q3(ing.current_stock)),
                    "theoretical_deducted": str(total(["ORDER_DEDUCTION"])),
                    "waste": str(total(["WASTE"])),
                    "manual_out": str(total(["OUT"])),
                    "purchased": str(total(["PURCHASE"]))})
    return out


# ---------- Recipes ----------
@router.get("/recipes")
def list_recipes(db: Session = Depends(get_db),
                 user=Depends(require_perm("recipes.view"))):
    products = (db.query(Product).filter(Product.deleted_at.is_(None))
                .order_by(Product.id).all())
    return [recipe_cost(db, p) for p in products]


@router.get("/recipes/{product_id}")
def get_recipe(product_id: int, db: Session = Depends(get_db),
               user=Depends(require_perm("recipes.view"))):
    p = db.get(Product, product_id)
    if not p or p.deleted_at:
        raise HTTPException(404, "Product not found")
    return recipe_cost(db, p)


@router.put("/recipes/{product_id}")
def set_recipe(product_id: int, data: RecipeIn, db: Session = Depends(get_db),
               user=Depends(require_perm("recipes.manage"))):
    p = db.get(Product, product_id)
    if not p or p.deleted_at:
        raise HTTPException(404, "Product not found")
    ids = [i.ingredient_id for i in data.items]
    if len(ids) != len(set(ids)):
        raise HTTPException(422, "Duplicate ingredient in recipe")
    for it in data.items:
        ing = db.get(Ingredient, it.ingredient_id)
        if not ing or ing.deleted_at or not ing.is_active:
            raise HTTPException(422, f"Ingredient {it.ingredient_id} unavailable")
    db.query(RecipeItem).filter_by(product_id=product_id).delete()
    db.flush()
    for it in data.items:
        db.add(RecipeItem(product_id=product_id, ingredient_id=it.ingredient_id,
                          quantity=it.quantity, waste_percent=it.waste_percent))
    audit(db, user.id, "recipe_updated", "product", product_id,
          {"items": len(data.items)})
    db.commit()
    return recipe_cost(db, p)


# ---------- Suppliers ----------
@router.get("/suppliers")
def list_suppliers(db: Session = Depends(get_db),
                   user=Depends(require_perm("suppliers.view"))):
    rows = (db.query(Supplier).filter(Supplier.deleted_at.is_(None))
            .order_by(Supplier.name).all())
    return [supplier_out(s) for s in rows]


@router.post("/suppliers", status_code=201)
def create_supplier(data: SupplierIn, db: Session = Depends(get_db),
                    user=Depends(require_perm("suppliers.manage"))):
    if data.email and "@" not in data.email:
        raise HTTPException(422, "Invalid email")
    if db.query(Supplier).filter_by(name=data.name).first():
        raise HTTPException(409, "Supplier name already exists")
    s = Supplier(**data.model_dump())
    db.add(s); db.flush()
    audit(db, user.id, "supplier_created", "supplier", s.id, {"name": s.name})
    db.commit(); db.refresh(s)
    return supplier_out(s)


@router.put("/suppliers/{sid}")
def update_supplier(sid: int, data: SupplierUpdate, db: Session = Depends(get_db),
                    user=Depends(require_perm("suppliers.manage"))):
    s = db.get(Supplier, sid)
    if not s or s.deleted_at:
        raise HTTPException(404, "Supplier not found")
    fields = data.model_dump(exclude_unset=True)
    if fields.get("email") and "@" not in fields["email"]:
        raise HTTPException(422, "Invalid email")
    if "name" in fields and fields["name"] != s.name and \
            db.query(Supplier).filter_by(name=fields["name"]).first():
        raise HTTPException(409, "Supplier name already exists")
    for k, v in fields.items():
        setattr(s, k, v)
    audit(db, user.id, "supplier_updated", "supplier", s.id, {})
    db.commit(); db.refresh(s)
    return supplier_out(s)


@router.delete("/suppliers/{sid}")
def delete_supplier(sid: int, db: Session = Depends(get_db),
                    user=Depends(require_perm("suppliers.manage"))):
    s = db.get(Supplier, sid)
    if not s or s.deleted_at:
        raise HTTPException(404, "Supplier not found")
    open_pos = (db.query(PurchaseOrder)
                .filter(PurchaseOrder.supplier_id == sid,
                        PurchaseOrder.status.in_(["DRAFT", "SENT", "PARTIALLY_RECEIVED"]))
                .count())
    if open_pos:
        raise HTTPException(409, "Supplier has open purchase orders")
    s.is_active = False
    s.deleted_at = datetime.now(timezone.utc)
    audit(db, user.id, "supplier_deleted", "supplier", s.id, {})
    db.commit()
    return {"ok": True}


# ---------- Purchase orders ----------
@router.get("/purchases")
def list_purchases(status: str | None = None, db: Session = Depends(get_db),
                   user=Depends(require_perm("purchases.view"))):
    q = db.query(PurchaseOrder)
    if status:
        q = q.filter(PurchaseOrder.status == status)
    return [purchase_out(po) for po in q.order_by(PurchaseOrder.id.desc()).all()]


@router.post("/purchases", status_code=201)
def create_purchase(data: PurchaseIn, db: Session = Depends(get_db),
                    user=Depends(require_perm("purchases.manage"))):
    sup = db.get(Supplier, data.supplier_id)
    if not sup or sup.deleted_at or not sup.is_active:
        raise HTTPException(422, "Invalid supplier_id")
    if not data.items:
        raise HTTPException(422, "Purchase order needs items")
    ids = [i.ingredient_id for i in data.items]
    if len(ids) != len(set(ids)):
        raise HTTPException(422, "Duplicate ingredient in purchase order")
    lines = []
    total = Decimal("0")
    for it in data.items:
        ing = db.get(Ingredient, it.ingredient_id)
        if not ing or ing.deleted_at:
            raise HTTPException(422, f"Ingredient {it.ingredient_id} unavailable")
        line_total = money_q(it.quantity * it.unit_cost)
        total += line_total
        lines.append((it, line_total))
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    count = db.query(PurchaseOrder).filter(
        PurchaseOrder.order_number.like(f"ACH-{today}-%")).count()
    po = PurchaseOrder(order_number=f"ACH-{today}-{count + 1:04d}",
                       supplier_id=data.supplier_id, status="DRAFT",
                       total=money_q(total), notes=data.notes, created_by=user.id)
    db.add(po); db.flush()
    for it, line_total in lines:
        db.add(PurchaseOrderItem(purchase_order_id=po.id,
                                 ingredient_id=it.ingredient_id,
                                 quantity_ordered=it.quantity,
                                 quantity_received=Decimal("0"),
                                 unit_cost=it.unit_cost, line_total=line_total))
    audit(db, user.id, "purchase_created", "purchase_order", po.id,
          {"order_number": po.order_number, "total": str(po.total)})
    db.commit(); db.refresh(po)
    return purchase_out(po)


def _purchase(db, pid):
    po = db.get(PurchaseOrder, pid)
    if not po:
        raise HTTPException(404, "Purchase order not found")
    return po


@router.get("/purchases/{pid}")
def get_purchase(pid: int, db: Session = Depends(get_db),
                 user=Depends(require_perm("purchases.view"))):
    return purchase_out(_purchase(db, pid))


@router.post("/purchases/{pid}/send")
def send_purchase(pid: int, db: Session = Depends(get_db),
                  user=Depends(require_perm("purchases.manage"))):
    po = _purchase(db, pid)
    if po.status != "DRAFT":
        raise HTTPException(409, f"Cannot send a {po.status} purchase order")
    po.status = "SENT"
    audit(db, user.id, "purchase_sent", "purchase_order", po.id, {})
    db.commit(); db.refresh(po)
    return purchase_out(po)


@router.post("/purchases/{pid}/cancel")
def cancel_purchase(pid: int, db: Session = Depends(get_db),
                    user=Depends(require_perm("purchases.manage"))):
    po = _purchase(db, pid)
    if po.status not in ("DRAFT", "SENT"):
        raise HTTPException(409, f"Cannot cancel a {po.status} purchase order")
    po.status = "CANCELLED"
    audit(db, user.id, "purchase_cancelled", "purchase_order", po.id, {})
    db.commit(); db.refresh(po)
    return purchase_out(po)


@router.post("/purchases/{pid}/receive")
def receive_purchase(pid: int, data: ReceiveIn, db: Session = Depends(get_db),
                     user=Depends(require_perm("purchases.manage"))):
    po = _purchase(db, pid)
    if po.status not in ("SENT", "PARTIALLY_RECEIVED"):
        raise HTTPException(409, f"Cannot receive a {po.status} purchase order")
    if not data.items:
        raise HTTPException(422, "items required")
    by_id = {it.id: it for it in po.items}
    # Validate everything before applying anything (atomic receipt).
    for r in data.items:
        it = by_id.get(r.item_id)
        if it is None:
            raise HTTPException(422, f"Item {r.item_id} does not belong to this order")
        remaining = Decimal(str(it.quantity_ordered)) - Decimal(str(it.quantity_received))
        if r.quantity > remaining:
            raise HTTPException(422, f"Quantity exceeds remaining {remaining} for item {r.item_id}")
    for r in data.items:
        it = by_id[r.item_id]
        ing = it.ingredient
        old_stock = Decimal(str(ing.current_stock))
        old_cost = Decimal(str(ing.unit_cost))
        apply_movement(db, ing, "PURCHASE", r.quantity, user_id=user.id,
                       reason=f"Réception {po.order_number}",
                       unit_cost=it.unit_cost, reference_type="purchase_order",
                       reference_id=po.id)
        # Weighted-average cost when there was existing stock.
        if old_stock > 0:
            ing.unit_cost = ((old_stock * old_cost + r.quantity * Decimal(str(it.unit_cost)))
                             / (old_stock + r.quantity)).quantize(Decimal("0.0001"))
        else:
            ing.unit_cost = it.unit_cost
        it.quantity_received = q3(Decimal(str(it.quantity_received)) + r.quantity)
    db.flush()
    fully = all(Decimal(str(it.quantity_received)) >= Decimal(str(it.quantity_ordered))
                for it in po.items)
    po.status = "RECEIVED" if fully else "PARTIALLY_RECEIVED"
    if fully:
        po.received_at = datetime.now(timezone.utc)
    audit(db, user.id, "purchase_received", "purchase_order", po.id,
          {"status": po.status})
    db.commit(); db.refresh(po)
    return purchase_out(po)
