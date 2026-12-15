from collections import defaultdict
from decimal import Decimal
from datetime import datetime, timezone, time, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import Order, OrderItem, Payment, Ingredient, RestaurantTable
from app.schemas import money
from app.core.deps import require_perm
from app.services.setup import get_restaurant_profile
router=APIRouter(prefix="/api/dashboard",tags=["dashboard"])

ORDER_STATUSES=["DRAFT","CONFIRMED","SENT_TO_KITCHEN","PREPARING","READY","SERVED","COMPLETED","CANCELLED"]
TABLE_STATUSES={"FREE":"free","OCCUPIED":"occupied","RESERVED":"reserved","BILL_REQUESTED":"bill_requested","OUT_OF_SERVICE":"out_of_service"}

@router.get("/summary")
def summary(db:Session=Depends(get_db),user=Depends(require_perm("dashboard.view"))):
    today=datetime.now(timezone.utc).date(); start=datetime.combine(today,time.min,tzinfo=timezone.utc)
    revenue=db.query(func.coalesce(func.sum(Payment.amount),0)).filter(Payment.created_at>=start).scalar() or Decimal("0")
    today_orders=db.query(Order).filter(Order.created_at>=start).count()
    avg=(Decimal(str(revenue))/today_orders) if today_orders else Decimal("0")
    active=db.query(Order).filter(Order.status.notin_(["COMPLETED","CANCELLED"])).count()
    popular=db.query(OrderItem.product_name,func.sum(OrderItem.quantity)).join(Order).filter(Order.status!="CANCELLED").group_by(OrderItem.product_name).order_by(func.sum(OrderItem.quantity).desc()).limit(5).all()
    # --- Milestone 8: real chart data ---
    # Revenue per day = payments received that day (same basis as
    # today_revenue); orders = orders created that day. Zero days included.
    first_day=today-timedelta(days=6)
    range_start=datetime.combine(first_day,time.min,tzinfo=timezone.utc)
    rev_by_day=defaultdict(lambda: Decimal("0"))
    for created_at,amount in db.query(Payment.created_at,Payment.amount).filter(Payment.created_at>=range_start).all():
        if created_at: rev_by_day[created_at.date()]+=Decimal(str(amount))
    orders_by_day=defaultdict(int)
    for (created_at,) in db.query(Order.created_at).filter(Order.created_at>=range_start).all():
        if created_at: orders_by_day[created_at.date()]+=1
    revenue_last_7_days=[{"day":(first_day+timedelta(days=i)).isoformat(),
                          "revenue":money(rev_by_day[first_day+timedelta(days=i)]),
                          "orders":orders_by_day[first_day+timedelta(days=i)]} for i in range(7)]
    status_counts=dict(db.query(Order.status,func.count(Order.id)).group_by(Order.status).all())
    orders_by_status=[{"status":s,"count":int(status_counts.get(s,0))} for s in ORDER_STATUSES]
    # Include any unexpected status so counts always sum to total orders.
    for s,c in status_counts.items():
        if s not in ORDER_STATUSES: orders_by_status.append({"status":s,"count":int(c)})
    methods=defaultdict(lambda: {"count":0,"amount":Decimal("0")})
    for method,amount in db.query(Payment.method,Payment.amount).filter(Payment.created_at>=start).all():
        methods[method]["count"]+=1; methods[method]["amount"]+=Decimal(str(amount))
    payment_methods_today=[{"method":m,"count":v["count"],"amount":money(v["amount"])}
                           for m,v in sorted(methods.items())]
    table_counts=dict(db.query(RestaurantTable.status,func.count(RestaurantTable.id))
                      .filter(RestaurantTable.deleted_at.is_(None)).group_by(RestaurantTable.status).all())
    tables={"total":int(sum(table_counts.values()))}
    for status,field in TABLE_STATUSES.items(): tables[field]=int(table_counts.get(status,0))
    profile=get_restaurant_profile(db)
    return {"today_revenue":money(revenue),"today_orders":today_orders,"average_order_value":money(avg),
    "active_orders":active,"popular_products":[{"name":n,"quantity_sold":int(q)} for n,q in popular],
    "low_stock_alerts":[{"id":i.id,"name":i.name,"unit":i.unit,"current_stock":str(i.current_stock),"min_stock":str(i.min_stock)} for i in db.query(Ingredient).filter(Ingredient.deleted_at.is_(None),Ingredient.is_active.is_(True)).all() if i.is_low_stock],
    "currency":profile["currency"],
    "revenue_last_7_days":revenue_last_7_days,"orders_by_status":orders_by_status,
    "payment_methods_today":payment_methods_today,"tables":tables}
