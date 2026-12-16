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
def _check_barcode_free(db,barcode,exclude_id=None):
    if not barcode: return
    q=db.query(Product).filter(Product.barcode==barcode)
    if exclude_id is not None: q=q.filter(Product.id!=exclude_id)
    if q.first(): raise HTTPException(409,"Barcode already used by another product")
@router.post("/products",status_code=201)
def create_product(data:ProductIn,db:Session=Depends(get_db),user=Depends(require_perm("products.manage"))):
    if not db.get(Category,data.category_id): raise HTTPException(422,"Invalid category_id")
    payload=data.model_dump(); payload["barcode"]=(payload.get("barcode") or "").strip() or None
    payload["image_url"]=(payload.get("image_url") or "").strip() or None
    _check_barcode_free(db,payload["barcode"])
    p=Product(**payload); db.add(p); db.flush(); audit(db,user.id,"product_created","product",p.id,{"name":p.name}); db.commit(); db.refresh(p); return product_out(p)
@router.get("/products/{pid}")
def get_product(pid:int,db:Session=Depends(get_db),user=Depends(get_current_user)):
    p=db.get(Product,pid)
    if not p or p.deleted_at: raise HTTPException(404,"Product not found")
    return product_out(p)
@router.put("/products/{pid}")
def update_product(pid:int,data:ProductUpdate,db:Session=Depends(get_db),user=Depends(require_perm("products.manage"))):
    p=db.get(Product,pid)
    if not p or p.deleted_at: raise HTTPException(404,"Product not found")
    updates=data.model_dump(exclude_unset=True)
    if "barcode" in updates:
        updates["barcode"]=(updates["barcode"] or "").strip() or None
        _check_barcode_free(db,updates["barcode"],exclude_id=p.id)
    if "image_url" in updates:
        updates["image_url"]=(updates["image_url"] or "").strip() or None
    for k,v in updates.items(): setattr(p,k,v)
    audit(db,user.id,"product_updated","product",p.id,{}); db.commit(); db.refresh(p); return product_out(p)
@router.delete("/products/{pid}")
def delete_product(pid:int,db:Session=Depends(get_db),user=Depends(require_perm("products.manage"))):
    p=db.get(Product,pid)
    if not p or p.deleted_at: raise HTTPException(404,"Product not found")
    p.is_available=False; p.deleted_at=datetime.now(timezone.utc)
    audit(db,user.id,"product_deleted","product",p.id,{}); db.commit(); return {"ok":True}
