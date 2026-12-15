"""Milestone 4 shared logic: cash expected balance + loyalty earning."""
from decimal import Decimal, ROUND_HALF_UP
from app.models import Payment, CashMovement, CashSession, LoyaltyTransaction, Customer
from app.services import audit

CENT = Decimal("0.01")


def _q(v):
    return Decimal(str(v)).quantize(CENT, rounding=ROUND_HALF_UP)


def current_open_session(db):
    return (db.query(CashSession).filter_by(status="OPEN")
            .order_by(CashSession.id.desc()).first())


def session_figures(db, session):
    """Server-side cash figures. Expected cash = float + CASH payments
    (refunds are negative CASH payments, so they subtract) + IN movements
    - OUT/EXPENSE/WITHDRAWAL movements. CARD/MIXED never touch the drawer."""
    payments = db.query(Payment).filter_by(cash_session_id=session.id).all()
    by_method = {}
    for p in payments:
        by_method[p.method] = by_method.get(p.method, Decimal("0")) + Decimal(str(p.amount))
    movements = db.query(CashMovement).filter_by(session_id=session.id).all()
    mov_in = sum((Decimal(str(m.amount)) for m in movements
                  if m.movement_type == "IN"), Decimal("0"))
    mov_out = sum((Decimal(str(m.amount)) for m in movements
                   if m.movement_type in ("OUT", "EXPENSE", "WITHDRAWAL")), Decimal("0"))
    cash_sales = by_method.get("CASH", Decimal("0"))
    expected = _q(Decimal(str(session.opening_float)) + cash_sales + mov_in - mov_out)
    refunds = -sum((Decimal(str(p.amount)) for p in payments
                    if Decimal(str(p.amount)) < 0), Decimal("0"))
    return {
        "expected_cash": expected,
        "cash_sales": _q(cash_sales),
        "card_sales": _q(by_method.get("CARD", Decimal("0"))),
        "mixed_sales": _q(by_method.get("MIXED", Decimal("0"))),
        "refunds": _q(refunds),
        "movements_in": _q(mov_in),
        "movements_out": _q(mov_out),
        "payments_count": len(payments),
        "orders_count": len({p.order_id for p in payments}),
    }


def earn_loyalty_for_order(db, order, user_id=None):
    """1 point per full 10 MAD of order total, once per order (ledger-guarded)."""
    if not order.customer_id:
        return 0
    existing = (db.query(LoyaltyTransaction)
                .filter_by(order_id=order.id)
                .filter(LoyaltyTransaction.points_delta > 0).first())
    if existing:
        return 0
    points = int(Decimal(str(order.total)) // Decimal("10"))
    if points <= 0:
        return 0
    customer = db.get(Customer, order.customer_id)
    if not customer:
        return 0
    customer.loyalty_points += points
    db.add(LoyaltyTransaction(customer_id=customer.id, order_id=order.id,
                              points_delta=points,
                              reason=f"Points gagnés — commande {order.order_number}",
                              created_by=user_id))
    audit(db, user_id, "loyalty_earned", "customer", customer.id,
          {"order_id": order.id, "points": points})
    return points
