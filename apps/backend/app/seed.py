"""Dev-only seed. Idempotent. Run: python -m app.seed  (change passwords in production!)"""
from decimal import Decimal
from app.database.base import Base
from app.database.session import engine, SessionLocal
from app.models import Role, Permission, User, Category, Product, DiningArea, RestaurantTable
from app.core.security import hash_password

ALL=["products.view","products.manage","orders.view","orders.create","orders.manage","orders.cancel","orders.discount","kitchen.view","kitchen.update","payments.create","dashboard.view","audit.view","users.manage","tables.view","tables.manage","tables.assign","reservations.view","reservations.manage"]
ROLE_PERMS={
 "SUPER_ADMIN":ALL,"OWNER":ALL,
 "MANAGER":[p for p in ALL if p!="users.manage"],
 "CASHIER":["products.view","orders.view","orders.create","orders.manage","payments.create","dashboard.view","tables.view","tables.assign","reservations.view","reservations.manage"],
 "WAITER":["products.view","orders.view","orders.create","orders.manage","kitchen.view","tables.view","tables.assign","reservations.view","reservations.manage"],
 "KITCHEN":["products.view","orders.view","kitchen.view","kitchen.update","tables.view"],
 "INVENTORY_MANAGER":["products.view","products.manage","dashboard.view"],
 "DELIVERY_DRIVER":["orders.view","orders.manage"],
}
USERS=[("admin","Admin123!","Admin","SUPER_ADMIN"),("manager","Manager123!","Manager","MANAGER"),
("cashier","Cashier123!","Cashier","CASHIER"),("waiter","Waiter123!","Waiter","WAITER"),("kitchen","Kitchen123!","Kitchen","KITCHEN")]
CATS=["Entrées","Plats","Desserts","Boissons"]
PRODUCTS=[("Salade Marocaine","Entrées","35"),("Harira","Entrées","25"),("Tajine Poulet Citron","Plats","75"),
("Couscous Royal","Plats","95"),("Brochettes Mixtes","Plats","85"),("Pastilla Poulet","Plats","70"),
("Cornes de Gazelle","Desserts","30"),("Thé à la Menthe","Boissons","15"),("Jus d'Avocat","Boissons","40")]
def seed(db=None):
    Base.metadata.create_all(bind=engine)
    own=db is None; db=db or SessionLocal()
    try:
        perms={}
        for name in ALL:
            p=db.query(Permission).filter_by(name=name).first() or Permission(name=name); db.add(p); db.flush(); perms[name]=p
        roles={}
        for rname,plist in ROLE_PERMS.items():
            r=db.query(Role).filter_by(name=rname).first() or Role(name=rname); db.add(r); db.flush()
            r.permissions=[perms[p] for p in plist]; roles[rname]=r
        for username,pwd,full,role in USERS:
            if not db.query(User).filter_by(username=username).first():
                u=User(username=username,full_name=full,password_hash=hash_password(pwd)); u.roles=[roles[role]]; db.add(u)
        cats={}
        for c in CATS:
            cat=db.query(Category).filter_by(name=c).first() or Category(name=c); db.add(cat); db.flush(); cats[c]=cat
        for name,cat,price in PRODUCTS:
            if not db.query(Product).filter_by(name=name).first():
                db.add(Product(name=name,category_id=cats[cat].id,price=Decimal(price),tax_rate=Decimal("10"),is_available=True))
        areas={}
        for i,name in enumerate(["Salle principale","Terrasse"]):
            a=db.query(DiningArea).filter_by(name=name).first() or DiningArea(name=name,sort_order=i)
            db.add(a); db.flush(); areas[name]=a
        for area_name,tname,cap,x,y in [("Salle principale","T1",2,0,0),("Salle principale","T2",4,1,0),
                ("Salle principale","T3",4,2,0),("Salle principale","T4",6,3,0),
                ("Terrasse","T5",2,0,0),("Terrasse","T6",4,1,0)]:
            if not db.query(RestaurantTable).filter_by(area_id=areas[area_name].id,name=tname).first():
                db.add(RestaurantTable(area_id=areas[area_name].id,name=tname,capacity=cap,pos_x=x,pos_y=y))
        db.commit(); print("Seed complete (dev-only users created/verified).")
    finally:
        if own: db.close()
if __name__=="__main__": seed()
