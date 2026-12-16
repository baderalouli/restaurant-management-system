"""Dev-only seed. Idempotent. Run: python -m app.seed  (change passwords in production!)"""
from decimal import Decimal
from app.database.base import Base
from app.database.session import engine, SessionLocal
from app.models import Role, Permission, User, Category, Product, DiningArea, RestaurantTable, Supplier, Ingredient, StockMovement, RecipeItem, DeliveryZone, Employee, Customer
from app.core.security import hash_password

ALL=["products.view","products.manage","orders.view","orders.create","orders.manage","orders.cancel","orders.discount","kitchen.view","kitchen.update","payments.create","dashboard.view","audit.view","users.manage","tables.view","tables.manage","tables.assign","reservations.view","reservations.manage","inventory.view","inventory.manage","inventory.adjust","inventory.override","recipes.view","recipes.manage","suppliers.view","suppliers.manage","purchases.view","purchases.manage","qr.view","qr.manage","cash.view","cash.open","cash.close","cash.movement","payments.refund","customers.view","customers.manage","loyalty.adjust","delivery.view","delivery.manage","delivery.update","employees.view","employees.manage","shifts.view","shifts.manage","attendance.view","attendance.manage","reports.view","notifications.view","notifications.manage","backups.view","backups.manage","backups.restore","hardware.view","hardware.manage","hardware.print","restaurant.manage","reports.email","tasks.view","tasks.claim","tasks.manage"]
ROLE_PERMS={
 "SUPER_ADMIN":ALL,"OWNER":ALL,
 "MANAGER":[p for p in ALL if p not in ("users.manage","backups.restore")],
 "CASHIER":["products.view","orders.view","orders.create","orders.manage","payments.create","dashboard.view","tables.view","tables.assign","reservations.view","reservations.manage","qr.view","cash.view","cash.open","cash.close","cash.movement","customers.view","customers.manage","delivery.view","delivery.manage","attendance.view","attendance.manage","notifications.view","hardware.view","hardware.print"],
 "WAITER":["products.view","orders.view","orders.create","orders.manage","kitchen.view","tables.view","tables.assign","reservations.view","reservations.manage","qr.view","customers.view","delivery.view","attendance.view","attendance.manage","notifications.view","hardware.print","tasks.view","tasks.claim"],
 "KITCHEN":["products.view","orders.view","kitchen.view","kitchen.update","tables.view","inventory.view","recipes.view","notifications.view","hardware.print"],
 "INVENTORY_MANAGER":["products.view","products.manage","dashboard.view","inventory.view","inventory.manage","inventory.adjust","recipes.view","recipes.manage","suppliers.view","suppliers.manage","purchases.view","purchases.manage","notifications.view"],
 "DELIVERY_DRIVER":["orders.view","orders.manage","delivery.view","delivery.update","customers.view","attendance.view","attendance.manage","notifications.view"],
}
USERS=[("admin","Admin123!","Admin","SUPER_ADMIN"),("manager","Manager123!","Manager","MANAGER"),
("cashier","Cashier123!","Cashier","CASHIER"),("waiter","Waiter123!","Waiter","WAITER"),("waiter2","Waiter123!","Waiter 2","WAITER"),("kitchen","Kitchen123!","Kitchen","KITCHEN"),("stock","Stock123!","Stock","INVENTORY_MANAGER"),("driver","Driver123!","Livreur","DELIVERY_DRIVER")]
CATS=["Entrées","Plats","Desserts","Boissons"]
# (nom, catégorie, prix MAD, image locale servie par le frontend)
PRODUCTS=[("Salade Marocaine","Entrées","35","/products/salade-marocaine.svg"),("Harira","Entrées","25","/products/harira.svg"),
("Tajine Poulet Citron","Plats","75","/products/tajine-poulet.svg"),("Couscous Royal","Plats","95","/products/couscous-royal.svg"),
("Brochettes Mixtes","Plats","85","/products/brochettes-mixtes.svg"),("Pastilla Poulet","Plats","70","/products/pastilla-poulet.svg"),
("Cornes de Gazelle","Desserts","30","/products/cornes-de-gazelle.svg"),("Thé à la Menthe","Boissons","15","/products/the-menthe.svg"),
("Jus d'Avocat","Boissons","40","/products/jus-avocat.svg")]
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
        for name,cat,price,image_url in PRODUCTS:
            prod=db.query(Product).filter_by(name=name).first()
            if not prod:
                db.add(Product(name=name,category_id=cats[cat].id,price=Decimal(price),tax_rate=Decimal("10"),is_available=True,image_url=image_url))
            elif prod.image_url!=image_url:
                # Re-seed idempotent : les bases existantes reçoivent l'image.
                prod.image_url=image_url
        areas={}
        for i,name in enumerate(["Salle principale","Terrasse"]):
            a=db.query(DiningArea).filter_by(name=name).first() or DiningArea(name=name,sort_order=i)
            db.add(a); db.flush(); areas[name]=a
        for area_name,tname,cap,x,y in [("Salle principale","T1",2,0,0),("Salle principale","T2",4,1,0),
                ("Salle principale","T3",4,2,0),("Salle principale","T4",6,3,0),
                ("Terrasse","T5",2,0,0),("Terrasse","T6",4,1,0)]:
            if not db.query(RestaurantTable).filter_by(area_id=areas[area_name].id,name=tname).first():
                db.add(RestaurantTable(area_id=areas[area_name].id,name=tname,capacity=cap,pos_x=x,pos_y=y))
        # --- Waiter tasks: T1-T3 -> waiter, T4-T6 -> waiter2 (only when
        # unassigned, so re-seeding never overrides a manager assignment) ---
        db.flush()
        _waiters={u.username:u for u in db.query(User).filter(
            User.username.in_(["waiter","waiter2"])).all()}
        for tname,uname in [("T1","waiter"),("T2","waiter"),("T3","waiter"),
                            ("T4","waiter2"),("T5","waiter2"),("T6","waiter2")]:
            t=db.query(RestaurantTable).filter_by(name=tname).first()
            if t is not None and t.waiter_id is None and uname in _waiters:
                t.waiter_id=_waiters[uname].id
        # --- Milestone 3 dev seed: supplier, ingredients, recipes (idempotent) ---
        sup=db.query(Supplier).filter_by(name="Souk Alimentation (démo)").first()
        if not sup:
            sup=Supplier(name="Souk Alimentation (démo)",contact_name="Contact démo",phone="0600000000")
            db.add(sup); db.flush()
        ING=[("Poulet","kg","20","5","45"),("Semoule","kg","30","10","12"),("Légumes","kg","25","8","10"),
             ("Tomate","kg","15","5","8"),("Lentilles","kg","10","3","18"),("Thé vert","kg","2","0.5","120"),
             ("Menthe","kg","3","1","20"),("Sucre","kg","10","3","7"),("Avocat","piece","40","10","6"),
             ("Lait","L","20","5","9")]
        ings={}
        for name,unit,stock,min_stock,cost in ING:
            ing=db.query(Ingredient).filter_by(name=name).first()
            if not ing:
                ing=Ingredient(name=name,unit=unit,current_stock=Decimal(stock),min_stock=Decimal(min_stock),
                               unit_cost=Decimal(cost),supplier_id=sup.id)
                db.add(ing); db.flush()
                db.add(StockMovement(ingredient_id=ing.id,movement_type="IN",quantity_delta=Decimal(stock),
                                     quantity_after=Decimal(stock),unit_cost=Decimal(cost),reason="Stock initial (seed démo)"))
            ings[name]=ing
        RECIPES={"Tajine Poulet Citron":[("Poulet","0.25","5"),("Légumes","0.15","10")],
                 "Couscous Royal":[("Semoule","0.2","2"),("Poulet","0.15","5"),("Légumes","0.2","10")],
                 "Harira":[("Tomate","0.1","5"),("Lentilles","0.05","0")],
                 "Thé à la Menthe":[("Thé vert","0.01","0"),("Menthe","0.02","10"),("Sucre","0.02","0")],
                 "Jus d'Avocat":[("Avocat","1","0"),("Lait","0.25","0"),("Sucre","0.03","0")]}
        for pname,items in RECIPES.items():
            prod=db.query(Product).filter_by(name=pname).first()
            if prod and not db.query(RecipeItem).filter_by(product_id=prod.id).count():
                for iname,qty,waste in items:
                    db.add(RecipeItem(product_id=prod.id,ingredient_id=ings[iname].id,
                                      quantity=Decimal(qty),waste_percent=Decimal(waste)))
        # --- Milestone 4 dev seed: zones, employees, demo customer (idempotent) ---
        for zname,fee,min_order,mins in [("Centre-ville","10","50",30),("Périphérie","20","80",45)]:
            if not db.query(DeliveryZone).filter_by(name=zname).first():
                db.add(DeliveryZone(name=zname,fee=Decimal(fee),min_order=Decimal(min_order),estimated_minutes=mins))
        POSITIONS={"admin":"Administrateur","manager":"Gérant","cashier":"Caissier","waiter":"Serveur","waiter2":"Serveur","kitchen":"Cuisinier","stock":"Magasinier","driver":"Livreur"}
        for username,pwd,full,role in USERS:
            u=db.query(User).filter_by(username=username).first()
            if u and not db.query(Employee).filter_by(user_id=u.id).first():
                db.add(Employee(user_id=u.id,full_name=full,position=POSITIONS.get(username),base_salary=Decimal("4000")))
        if not db.query(Customer).filter_by(phone="0600000001").first():
            db.add(Customer(name="Client Démo",phone="0600000001",address="Adresse démo"))
        db.commit(); print("Seed complete (dev-only users created/verified).")
    finally:
        if own: db.close()
if __name__=="__main__": seed()
