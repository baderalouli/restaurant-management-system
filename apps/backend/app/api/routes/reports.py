"""Milestone 5: sales / tax / inventory reports with CSV + PDF export.

All figures are computed from orders/payments rows (never constants) and
reconcile with the underlying data. Revenue counts non-cancelled orders in
the period by order creation date; payment breakdown counts payments by
payment date. Money is Decimal, serialized as strings.
"""
import csv
import io
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import Order, Payment, Ingredient, Product, Category, User
from app.schemas import money
from app.core.deps import require_perm

router = APIRouter(prefix="/api/reports", tags=["reports"])
CENT = Decimal("0.01")


def _q(v):
    return Decimal(str(v)).quantize(CENT, rounding=ROUND_HALF_UP)


def _period(date_from, date_to):
    today = datetime.now(timezone.utc).date()
    d_from = date_from or (today - timedelta(days=29))
    d_to = date_to or today
    if d_to < d_from:
        raise HTTPException(422, "date_to before date_from")
    start = datetime.combine(d_from, time.min, tzinfo=timezone.utc)
    end = datetime.combine(d_to + timedelta(days=1), time.min, tzinfo=timezone.utc)
    return d_from, d_to, start, end


def _orders_in(db, start, end):
    return (db.query(Order)
            .filter(Order.created_at >= start, Order.created_at < end,
                    Order.status != "CANCELLED")
            .order_by(Order.id).all())


def sales_data(db, date_from=None, date_to=None):
    d_from, d_to, start, end = _period(date_from, date_to)
    orders = _orders_in(db, start, end)
    revenue = sum((Decimal(str(o.total)) for o in orders), Decimal("0"))
    tax = sum((Decimal(str(o.tax_total)) for o in orders), Decimal("0"))
    discount = sum((Decimal(str(o.discount_total)) for o in orders), Decimal("0"))
    fees = sum((Decimal(str(o.delivery_fee or 0)) for o in orders), Decimal("0"))
    by_day = defaultdict(lambda: {"orders": 0, "revenue": Decimal("0")})
    by_product = defaultdict(lambda: {"quantity": 0, "revenue": Decimal("0")})
    by_category = defaultdict(lambda: {"quantity": 0, "revenue": Decimal("0")})
    by_waiter = defaultdict(lambda: {"orders": 0, "revenue": Decimal("0")})
    cat_names = {p.id: (db.get(Category, p.category_id).name
                        if db.get(Category, p.category_id) else "—")
                 for p in db.query(Product).all()}
    user_names = {u.id: (u.full_name or u.username)
                  for u in db.query(User).all()}
    for o in orders:
        day = o.created_at.date().isoformat() if o.created_at else "?"
        by_day[day]["orders"] += 1
        by_day[day]["revenue"] += Decimal(str(o.total))
        wname = user_names.get(o.waiter_id, "Sans serveur")
        by_waiter[wname]["orders"] += 1
        by_waiter[wname]["revenue"] += Decimal(str(o.total))
        for item in o.items:
            line = Decimal(str(item.line_total))
            by_product[item.product_name]["quantity"] += item.quantity
            by_product[item.product_name]["revenue"] += line
            cname = cat_names.get(item.product_id, "—")
            by_category[cname]["quantity"] += item.quantity
            by_category[cname]["revenue"] += line
    payments = (db.query(Payment)
                .filter(Payment.created_at >= start, Payment.created_at < end)
                .all())
    by_method = defaultdict(lambda: {"count": 0, "amount": Decimal("0")})
    for p in payments:
        by_method[p.method]["count"] += 1
        by_method[p.method]["amount"] += Decimal(str(p.amount))
    return {
        "date_from": d_from.isoformat(), "date_to": d_to.isoformat(),
        "orders_count": len(orders), "revenue": money(revenue),
        "tax_total": money(tax), "discount_total": money(discount),
        "delivery_fees": money(fees),
        "average_order": money(revenue / len(orders)) if orders else "0.00",
        "by_day": [{"day": k, "orders": v["orders"],
                    "revenue": money(v["revenue"])}
                   for k, v in sorted(by_day.items())],
        "by_product": sorted(
            [{"name": k, "quantity": v["quantity"],
              "revenue": money(v["revenue"])} for k, v in by_product.items()],
            key=lambda x: Decimal(x["revenue"]), reverse=True),
        "by_category": sorted(
            [{"name": k, "quantity": v["quantity"],
              "revenue": money(v["revenue"])} for k, v in by_category.items()],
            key=lambda x: Decimal(x["revenue"]), reverse=True),
        "by_waiter": sorted(
            [{"name": k, "orders": v["orders"],
              "revenue": money(v["revenue"])} for k, v in by_waiter.items()],
            key=lambda x: Decimal(x["revenue"]), reverse=True),
        "by_payment_method": [{"method": k, "count": v["count"],
                               "amount": money(v["amount"])}
                              for k, v in sorted(by_method.items())],
    }


@router.get("/sales")
def sales(date_from: date | None = None, date_to: date | None = None,
          db: Session = Depends(get_db),
          user=Depends(require_perm("reports.view"))):
    return sales_data(db, date_from, date_to)


@router.get("/tax")
def tax(date_from: date | None = None, date_to: date | None = None,
        db: Session = Depends(get_db),
        user=Depends(require_perm("reports.view"))):
    d_from, d_to, start, end = _period(date_from, date_to)
    orders = _orders_in(db, start, end)
    by_rate = defaultdict(lambda: {"base": Decimal("0"), "tax": Decimal("0")})
    for o in orders:
        for item in o.items:
            rate = str(Decimal(str(item.tax_rate)).quantize(CENT))
            line = Decimal(str(item.line_total))
            by_rate[rate]["base"] += line
            by_rate[rate]["tax"] += _q(line * Decimal(str(item.tax_rate)) / 100)
    return {"date_from": d_from.isoformat(), "date_to": d_to.isoformat(),
            "taxable_base": money(sum((v["base"] for v in by_rate.values()),
                                      Decimal("0"))),
            "tax_total": money(sum((Decimal(str(o.tax_total)) for o in orders),
                                   Decimal("0"))),
            "by_rate": [{"rate": k, "base": money(v["base"]),
                         "tax": money(v["tax"])}
                        for k, v in sorted(by_rate.items())]}


@router.get("/inventory")
def inventory(db: Session = Depends(get_db),
              user=Depends(require_perm("reports.view"))):
    items = (db.query(Ingredient)
             .filter(Ingredient.deleted_at.is_(None))
             .order_by(Ingredient.name).all())
    rows = []
    total = Decimal("0")
    for i in items:
        value = _q(Decimal(str(i.current_stock)) * Decimal(str(i.unit_cost)))
        total += value
        rows.append({"name": i.name, "unit": i.unit,
                     "current_stock": str(Decimal(str(i.current_stock))
                                          .quantize(Decimal("0.001"))),
                     "min_stock": str(Decimal(str(i.min_stock))
                                      .quantize(Decimal("0.001"))),
                     "unit_cost": str(Decimal(str(i.unit_cost))
                                      .quantize(Decimal("0.0001"))),
                     "value": money(value), "low_stock": i.is_low_stock})
    return {"total_value": money(total),
            "low_stock_count": sum(1 for r in rows if r["low_stock"]),
            "items": rows}


def sales_csv_bytes(data):
    """CSV export bytes for a sales_data() dict (also e-mail attachment)."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Rapport des ventes", data["date_from"], data["date_to"]])
    w.writerow(["Commandes", data["orders_count"]])
    w.writerow(["Chiffre d'affaires (MAD)", data["revenue"]])
    w.writerow(["TVA (MAD)", data["tax_total"]])
    w.writerow(["Remises (MAD)", data["discount_total"]])
    w.writerow(["Frais de livraison (MAD)", data["delivery_fees"]])
    w.writerow(["Panier moyen (MAD)", data["average_order"]])
    w.writerow([])
    w.writerow(["Jour", "Commandes", "Revenu (MAD)"])
    for r in data["by_day"]:
        w.writerow([r["day"], r["orders"], r["revenue"]])
    w.writerow([])
    w.writerow(["Produit", "Quantité", "Revenu (MAD)"])
    for r in data["by_product"]:
        w.writerow([r["name"], r["quantity"], r["revenue"]])
    w.writerow([])
    w.writerow(["Catégorie", "Quantité", "Revenu (MAD)"])
    for r in data["by_category"]:
        w.writerow([r["name"], r["quantity"], r["revenue"]])
    w.writerow([])
    w.writerow(["Serveur", "Commandes", "Revenu (MAD)"])
    for r in data["by_waiter"]:
        w.writerow([r["name"], r["orders"], r["revenue"]])
    w.writerow([])
    w.writerow(["Méthode de paiement", "Nombre", "Montant (MAD)"])
    for r in data["by_payment_method"]:
        w.writerow([r["method"], r["count"], r["amount"]])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


@router.get("/sales.csv")
def sales_csv(date_from: date | None = None, date_to: date | None = None,
              db: Session = Depends(get_db),
              user=Depends(require_perm("reports.view"))):
    data = sales_data(db, date_from, date_to)
    return Response(content=sales_csv_bytes(data),
                    media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition":
                             "attachment; filename=rapport-ventes.csv"})


def _pdf_bytes(lines):
    """Minimal valid multi-line PDF (Helvetica, latin-1) — no extra deps."""
    def esc(t):
        return (t.replace("\\", "\\\\").replace("(", "\\(")
                 .replace(")", "\\)"))
    content = ["BT /F1 11 Tf 50 800 Td 14 TL"]
    for line in lines:
        safe = line.encode("latin-1", "replace").decode("latin-1")
        content.append(f"({esc(safe)}) Tj T*")
    content.append("ET")
    stream = "\n".join(content).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i, obj)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += (b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF"
            % (len(objects) + 1, xref))
    return bytes(out)


@router.get("/sales.pdf")
def sales_pdf(date_from: date | None = None, date_to: date | None = None,
              db: Session = Depends(get_db),
              user=Depends(require_perm("reports.view"))):
    data = sales_data(db, date_from, date_to)
    lines = [f"Rapport des ventes {data['date_from']} au {data['date_to']}",
             f"Commandes : {data['orders_count']}",
             f"Chiffre d'affaires : {data['revenue']} MAD",
             f"TVA : {data['tax_total']} MAD",
             f"Remises : {data['discount_total']} MAD",
             f"Frais de livraison : {data['delivery_fees']} MAD",
             f"Panier moyen : {data['average_order']} MAD", "",
             "Par jour :"]
    lines += [f"  {r['day']}  {r['orders']} commandes  {r['revenue']} MAD"
              for r in data["by_day"]]
    lines += ["", "Par produit :"]
    lines += [f"  {r['name']}  x{r['quantity']}  {r['revenue']} MAD"
              for r in data["by_product"]]
    lines += ["", "Par methode de paiement :"]
    lines += [f"  {r['method']}  {r['count']}  {r['amount']} MAD"
              for r in data["by_payment_method"]]
    return Response(content=_pdf_bytes(lines), media_type="application/pdf",
                    headers={"Content-Disposition":
                             "attachment; filename=rapport-ventes.pdf"})
