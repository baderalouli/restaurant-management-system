from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import Category, Product
from app.schemas import CategoryIn, ProductIn, ProductUpdate, product_out
from app.core.deps import get_current_user, require_perm
from app.services import audit
router=APIRouter(prefix="/api",tags=["products"])
@router.get("/categories")
def list_cats(db:Session=Depends(get_db),user=Depends(get_current_user)):
    return [{"id":c.id,"name":c.name} for c in db.query(Category).order_by(Category.id).all()]
@router.post("/categories",status_code=201)
def create_cat(data:CategoryIn,db:Session=Depends(get_db),user=Depends(require_perm("products.manage"))):
    if db.query(Category).filter_by(name=data.name).first(): raise HTTPException(409,"Category exists")
    c=Category(name=data.name); db.add(c); db.commit(); db.refresh(c); return {"id":c.id,"name":c.name}
@router.get("/products")
def list_products(search:str|None=None,category_id:int|None=None,db:Session=Depends(get_db),user=Depends(get_current_user)):
    q=db.query(Product).filter(Product.deleted_at.is_(None))
    if search: q=q.filter(Product.name.ilike(f"%{search}%"))
    if category_id: q=q.filter(Product.category_id==category_id)
    return [product_out(p) for p in q.order_by(Product.id).all()]
@router.post("/products",status_code=201)
def create_product(data:ProductIn,db:Session=Depends(get_db),user=Depends(require_perm("products.manage"))):
    if not db.get(Category,data.category_id): raise HTTPException(422,"Invalid category_id")
    p=Product(**data.model_dump()); db.add(p); db.flush(); audit(db,user.id,"product_created","product",p.id,{"name":p.name}); db.commit(); db.refresh(p); return product_out(p)
@router.get("/products/{pid}")
def get_product(pid:int,db:Session=Depends(get_db),user=Depends(get_current_user)):
    p=db.get(Product,pid)
    if not p or p.deleted_at: raise HTTPException(404,"Product not found")
    return product_out(p)
@router.put("/products/{pid}")
def update_product(pid:int,data:ProductUpdate,db:Session=Depends(get_db),user=Depends(require_perm("products.manage"))):
    p=db.get(Product,pid)
    if not p or p.deleted_at: raise HTTPException(404,"Product not found")
    for k,v in data.model_dump(exclude_unset=True).items(): setattr(p,k,v)
    audit(db,user.id,"product_updated","product",p.id,{}); db.commit(); db.refresh(p); return product_out(p)
@router.delete("/products/{pid}")
def delete_product(pid:int,db:Session=Depends(get_db),user=Depends(require_perm("products.manage"))):
    p=db.get(Product,pid)
    if not p or p.deleted_at: raise HTTPException(404,"Product not found")
    p.is_available=False; p.deleted_at=datetime.now(timezone.utc)
    audit(db,user.id,"product_deleted","product",p.id,{}); db.commit(); return {"ok":True}
