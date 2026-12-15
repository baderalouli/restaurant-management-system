from decimal import Decimal
from datetime import datetime, timezone, time
from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import Order, OrderItem, Payment, Ingredient
from app.schemas import money
from app.core.deps import require_perm
from app.core.config import settings
router=APIRouter(prefix="/api/dashboard",tags=["dashboard"])
@router.get("/summary")
def summary(db:Session=Depends(get_db),user=Depends(require_perm("dashboard.view"))):
    today=datetime.now(timezone.utc).date(); start=datetime.combine(today,time.min,tzinfo=timezone.utc)
    revenue=db.query(func.coalesce(func.sum(Payment.amount),0)).filter(Payment.created_at>=start).scalar() or Decimal("0")
    today_orders=db.query(Order).filter(Order.created_at>=start).count()
    avg=(Decimal(str(revenue))/today_orders) if today_orders else Decimal("0")
    active=db.query(Order).filter(Order.status.notin_(["COMPLETED","CANCELLED"])).count()
    popular=db.query(OrderItem.product_name,func.sum(OrderItem.quantity)).join(Order).filter(Order.status!="CANCELLED").group_by(OrderItem.product_name).order_by(func.sum(OrderItem.quantity).desc()).limit(5).all()
    return {"today_revenue":money(revenue),"today_orders":today_orders,"average_order_value":money(avg),
    "active_orders":active,"popular_products":[{"name":n,"quantity_sold":int(q)} for n,q in popular],
    "low_stock_alerts":[{"id":i.id,"name":i.name,"unit":i.unit,"current_stock":str(i.current_stock),"min_stock":str(i.min_stock)} for i in db.query(Ingredient).filter(Ingredient.deleted_at.is_(None),Ingredient.is_active.is_(True)).all() if i.is_low_stock],"currency":settings.CURRENCY}
