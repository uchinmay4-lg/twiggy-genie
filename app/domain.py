"""Domain and persistence. All order safety checks run outside the LLM."""
import hashlib, hmac, json, math, os, secrets, sqlite3, time, unicodedata
from contextlib import contextmanager
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, Field, field_validator

ROOT = Path(__file__).resolve().parents[1]
DB = os.getenv("TWIGGY_DB", str(ROOT / "data" / "twiggy.db"))
DEFAULT_DATA = ROOT / "data" / "official.json"
DATA = os.getenv("TWIGGY_DATA", str(DEFAULT_DATA if DEFAULT_DATA.exists() else ROOT / "data" / "demo.json"))
CITY_COORDS = {"bengaluru":(12.9716,77.5946),"mumbai":(19.076,72.8777),"delhi":(28.6139,77.209),"hyderabad":(17.385,78.4867),"chennai":(13.0827,80.2707),"pune":(18.5204,73.8567)}
Diet = Literal["veg","jain","eggetarian","nonveg"]
Spice = Literal["mild","medium","hot"]
Status = Literal["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED","CANCELLED"]

class RuleError(Exception): pass
def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).casefold().strip().replace("_"," ").replace("-"," ")
    return " ".join(s.split())
def allergen(s: str) -> str:
    s = norm(s)
    return {"peanuts":"peanut","groundnut":"peanut","groundnuts":"peanut","milk":"dairy","milk products":"dairy","eggs":"egg","tree nuts":"tree nut","cashew":"tree nut","cashews":"tree nut","almonds":"tree nut","almond":"tree nut","soybean":"soy","soya":"soy","wheat":"gluten"}.get(s,s)
def allergen_set(vals):
    result = {allergen(str(v)) for v in vals if str(v).strip()}
    # Broad nut allergy must cover both classes; do not assume peanut is a tree nut.
    if "nuts" in result or "nut" in result: result.update({"peanut","tree nut"})
    if "dairy" in result: result.add("milk")
    return result

class Profile(BaseModel):
    diet: Diet = "veg"
    allergens: list[str] = Field(default_factory=list, max_length=30)
    city: str = Field(min_length=2,max_length=80)
    budget: int = Field(default=500, ge=1,le=100000)
    address: str = Field(default="", max_length=300)
    latitude: float | None = Field(default=None,ge=-90,le=90)
    longitude: float | None = Field(default=None,ge=-180,le=180)
    @field_validator("city")
    @classmethod
    def city_alias(cls,v): return {"bangalore":"Bengaluru","new delhi":"Delhi"}.get(norm(v),v.strip())

class OrderConstraints(BaseModel):
    max_total: int | None = Field(default=None, ge=1, le=100000)
    max_eta: int | None = Field(default=None,ge=1)
    diets: list[Diet] = Field(default_factory=list)
    allergens: list[str] = Field(default_factory=list,max_length=30)

class Dish(BaseModel):
    id: str
    restaurant_id: str
    name: str
    price: int = Field(gt=0)
    diet: Diet
    allergens: list[str] | None
    spice: Spice
    prep_minutes: int = Field(ge=0)
    available: bool = True
    veg_type: Literal["veg","egg","nonveg"] | None = None
    jain_friendly: bool | None = None
    spice_level: int | None = Field(default=None,ge=0,le=5)
    rating: float | None = Field(default=None,ge=0,le=5)
class Restaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float = Field(ge=0,le=5)
    latitude: float = Field(ge=-90,le=90)
    longitude: float = Field(ge=-180,le=180)
    is_open: bool
    open_hours: str | None = None
    price_band: int | None = Field(default=None,ge=1,le=4)
    # Descriptions are intentionally never passed to the AI.
class RestaurantHit(Restaurant):
    min_price: int
    eta_minutes: int
    matching_dishes: list[Dish]
class CartLine(BaseModel):
    dish: Dish
    quantity: int
    subtotal: int
class Cart(BaseModel):
    items: list[CartLine]
    subtotal: int
    delivery_fee: int
    total: int
    budget: int
    revision: int
    eta_minutes: int
class Preview(BaseModel):
    confirmation_id: str
    expires_at: float
    requires_second_confirmation: bool
    cart: Cart
class Approval(BaseModel):
    approval_id: str
class Order(BaseModel):
    id: str
    status: Status
    total: int
    items: list[CartLine]
    placed_at: float
    eta_minutes: int

@contextmanager
def connection(write=False):
    Path(DB).parent.mkdir(parents=True, exist_ok=True)
    db=sqlite3.connect(DB, timeout=10)
    db.row_factory=sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        if write: db.execute("BEGIN IMMEDIATE")
        yield db
        if write: db.commit()
    except Exception:
        db.rollback(); raise
    finally: db.close()

def init():
    with connection() as db:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE,password TEXT,profile TEXT NOT NULL,revision INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS tokens(digest TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS cart(user_id TEXT REFERENCES users(id),dish_id TEXT,quantity INTEGER CHECK(quantity>0),PRIMARY KEY(user_id,dish_id));
        CREATE TABLE IF NOT EXISTS confirmations(digest TEXT PRIMARY KEY,user_id TEXT REFERENCES users(id),revision INTEGER,total INTEGER,expires REAL,used INTEGER DEFAULT 0,approval TEXT);
        CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,user_id TEXT REFERENCES users(id),snapshot TEXT,cancelled INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS constraints(user_id TEXT PRIMARY KEY REFERENCES users(id), data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS agent_state(user_id TEXT PRIMARY KEY REFERENCES users(id),state TEXT NOT NULL);
        """)
    load_catalog()

def load_catalog():
    global RESTAURANTS,DISHES,DISHES_BY_RESTAURANT
    raw=json.loads(Path(DATA).read_text())
    rests=[Restaurant.model_validate(r) for r in raw["restaurants"]]
    dishes=[Dish.model_validate(d) for d in raw["dishes"]]
    RESTAURANTS={r.id:r for r in rests}; DISHES={d.id:d for d in dishes}
    if len(RESTAURANTS)!=len(rests) or len(DISHES)!=len(dishes): raise ValueError("Duplicate IDs in catalog")
    if any(d.restaurant_id not in RESTAURANTS for d in dishes): raise ValueError("Unknown restaurant FK")
    DISHES_BY_RESTAURANT={rid:[] for rid in RESTAURANTS}
    for dish in dishes: DISHES_BY_RESTAURANT[dish.restaurant_id].append(dish)
    global DISH_NAMES
    DISH_NAMES={catalogue_term(x.name) for x in dishes}


def digest(token): return hashlib.sha256(token.encode()).hexdigest()
def new_token(db, uid):
    token=secrets.token_urlsafe(32)
    db.execute("INSERT INTO tokens VALUES(?,?,?)",(digest(token),uid,time.time()+86400*7))
    return token
def password_hash(password,salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+":"+hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(salt),600000).hex()
def create_user(profile, email=None, password=None):
    uid=secrets.token_hex(16)
    with connection(True) as db:
        try:
            db.execute("INSERT INTO users(id,email,password,profile) VALUES(?,?,?,?)",(uid,email.casefold().strip() if email else None,password_hash(password) if password else None,profile.model_dump_json()))
        except sqlite3.IntegrityError: raise RuleError("Email is already registered.")
        return new_token(db,uid)
def login(email,password):
    with connection(True) as db:
        u=db.execute("SELECT * FROM users WHERE email=?",(email.casefold().strip(),)).fetchone()
        if not u or not u["password"] or not hmac.compare_digest(password_hash(password,u["password"].split(":")[0]),u["password"]): raise RuleError("Invalid email or password.")
        return new_token(db,u["id"])
def authenticate(token):
    if not token: raise RuleError("Bearer token required.")
    with connection() as db:
        row=db.execute("SELECT user_id FROM tokens WHERE digest=? AND expires>?",(digest(token),time.time())).fetchone()
        if not row: raise RuleError("Invalid or expired bearer token.")
        return row["user_id"]
def profile_for(db,uid):
    row=db.execute("SELECT profile,revision FROM users WHERE id=?",(uid,)).fetchone()
    if not row: raise RuleError("Unknown user")
    return Profile.model_validate_json(row["profile"]),row["revision"]
def get_profile(uid):
    with connection() as db: return profile_for(db,uid)[0]
def set_profile(uid,profile):
    with connection(True) as db:
        db.execute("UPDATE users SET profile=?,revision=revision+1 WHERE id=?",(profile.model_dump_json(),uid))
        db.execute("DELETE FROM cart WHERE user_id=?",(uid,))
        db.execute("DELETE FROM agent_state WHERE user_id=?",(uid,))
        db.execute("DELETE FROM constraints WHERE user_id=?",(uid,))
    return profile
def constraints_for(db,uid):
    row=db.execute("SELECT data FROM constraints WHERE user_id=?",(uid,)).fetchone()
    return OrderConstraints.model_validate_json(row["data"]) if row else OrderConstraints()

def restrict_order(uid,max_total=None,max_eta=None,diet=None,exclude_allergens=()):
    # This only tightens constraints. An AI tool cannot remove profile restrictions.
    with connection(True) as db:
        old=constraints_for(db,uid)
        def tighten(a,b): return min(x for x in (a,b) if x is not None) if a is not None or b is not None else None
        c=OrderConstraints(max_total=tighten(old.max_total,max_total),max_eta=tighten(old.max_eta,max_eta),diets=list(set(old.diets+([diet] if diet else []))),allergens=sorted(set(old.allergens+list(exclude_allergens))))
        db.execute("INSERT INTO constraints VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET data=excluded.data",(uid,c.model_dump_json()))
        db.execute("UPDATE users SET revision=revision+1 WHERE id=?",(uid,))
        return c

def compatible(d,profile,excluded=()):
    diet_ok = profile.diet=="nonveg" or (profile.diet=="veg" and d.diet in {"veg","jain"}) or (profile.diet=="jain" and d.diet=="jain") or (profile.diet=="eggetarian" and d.diet in {"veg","jain","eggetarian"})
    if not diet_ok or not d.available: return False
    avoids=allergen_set(profile.allergens+list(excluded))
    return not avoids or (d.allergens is not None and not (avoids & allergen_set(d.allergens)))
def distance_km(p,r):
    coord=CITY_COORDS.get(norm(p.city))
    if p.latitude is not None and p.longitude is not None: coord=(p.latitude,p.longitude)
    if coord is None: raise RuleError("Set delivery coordinates for this city.")
    a,b,c,d=map(math.radians,[*coord,r.latitude,r.longitude])
    x=math.sin((c-a)/2)**2+math.cos(a)*math.cos(c)*math.sin((d-b)/2)**2
    return 6371*2*math.asin(math.sqrt(min(1,x)))
def eta(p,r,d): return d.prep_minutes+max(5,math.ceil(distance_km(p,r)/20*60))
def catalogue_term(text):
    import re
    return re.sub(r"\b(?:beriyani|biriyani|biryanis)\b","biryani",norm(text))

def is_dish_term(term):
    return any(" "+term+" " in " "+name+" " for name in globals().get("DISH_NAMES",()))

def menu_filter(uid,restaurant_id=None,cuisine=None,query=None,max_price=None,min_rating=None,max_eta=None,veg=None,diet=None,spice=None,exclude_allergens=(),limit=30):
    with connection() as db:
        p,_=profile_for(db,uid); constraints=constraints_for(db,uid)
    hits=[]
    term=catalogue_term(query or "")
    strict=bool(term and is_dish_term(term))
    if diet is not None:
        requested=p.model_copy(update={"diet":diet})
    else: requested=p
    for r in RESTAURANTS.values():
        if restaurant_id is not None and r.id!=restaurant_id: continue
        if norm(r.city)!=norm(p.city) or not r.is_open: continue
        if cuisine and norm(cuisine) not in norm(r.cuisine): continue
        if min_rating is not None and r.rating<min_rating: continue
        ds=[]
        for d in DISHES_BY_RESTAURANT[r.id]:
            if not compatible(d,p,exclude_allergens) or not compatible(d,requested,exclude_allergens): continue
            if constraints.diets and not all(compatible(d,p.model_copy(update={"diet":diet}),constraints.allergens) for diet in constraints.diets): continue
            if not compatible(d,p,constraints.allergens): continue
            if d.price>p.budget or (constraints.max_total is not None and d.price>constraints.max_total): continue
            if veg is True and d.diet not in {"veg","jain"}: continue
            if veg is False and d.diet in {"veg","jain"}: continue
            if term:
                if strict:
                    if " "+term+" " not in " "+catalogue_term(d.name)+" ": continue
                elif term not in norm(r.name) and term not in norm(r.cuisine): continue
            if max_price is not None and d.price>max_price: continue
            if spice and d.spice!=spice: continue
            e=eta(p,r,d)
            if (max_eta is not None and e>max_eta) or (constraints.max_eta is not None and e>constraints.max_eta): continue
            ds.append(d)
        if ds:
            ds.sort(key=lambda d:(d.price,eta(p,r,d),d.id))
            hits.append(RestaurantHit(**r.model_dump(),min_price=min(d.price for d in ds),eta_minutes=min(eta(p,r,d) for d in ds),matching_dishes=ds))
    hits.sort(key=lambda r:(r.eta_minutes,-r.rating,r.id))
    return hits[:limit]
def cart_for(db,uid):
    p,rev=profile_for(db,uid)
    items=[]; delays=[]
    for row in db.execute("SELECT dish_id,quantity FROM cart WHERE user_id=? ORDER BY dish_id",(uid,)):
        d=DISHES.get(row["dish_id"])
        if d is None: raise RuleError("Cart contains unavailable item. Clear cart.")
        r=RESTAURANTS[d.restaurant_id]
        items.append(CartLine(dish=d,quantity=row["quantity"],subtotal=d.price*row["quantity"]))
        delays.append(eta(p,r,d))
    subtotal=sum(i.subtotal for i in items)
    # Demo has no delivery charge. Replace if official pricing rules specify it.
    constraints=constraints_for(db,uid)
    budget=min(p.budget,constraints.max_total) if constraints.max_total is not None else p.budget
    return Cart(items=items,subtotal=subtotal,delivery_fee=0,total=subtotal,budget=budget,revision=rev,eta_minutes=max(delays,default=0))
def view(uid):
    with connection() as db: return cart_for(db,uid)
def assert_cart_safe(db,uid,cart):
    p,_=profile_for(db,uid)
    constraints=constraints_for(db,uid)
    for line in cart.items:
        d=line.dish; r=RESTAURANTS[d.restaurant_id]
        if not r.is_open or norm(r.city)!=norm(p.city): raise RuleError("Restaurant is closed or outside your city.")
        if not compatible(d,p,constraints.allergens) or not all(compatible(d,p.model_copy(update={"diet":diet}),constraints.allergens) for diet in constraints.diets): raise RuleError("Item conflicts with your diet, allergies, or availability.")
        if constraints.max_eta is not None and eta(p,r,d)>constraints.max_eta: raise RuleError("Item exceeds requested ETA.")
    if cart.total>cart.budget: raise RuleError(f"Cart total ₹{cart.total} exceeds allowed budget ₹{cart.budget}.")
def modify(uid,dish_id,quantity,add=False):
    with connection(True) as db:
        if dish_id not in DISHES: raise RuleError("Unknown dish ID.")
        old=db.execute("SELECT quantity FROM cart WHERE user_id=? AND dish_id=?",(uid,dish_id)).fetchone()
        q=quantity+(old["quantity"] if add and old else 0)
        if q<0 or q>50: raise RuleError("Quantity must be between 0 and 50.")
        if q==0: db.execute("DELETE FROM cart WHERE user_id=? AND dish_id=?",(uid,dish_id))
        else: db.execute("INSERT INTO cart VALUES(?,?,?) ON CONFLICT(user_id,dish_id) DO UPDATE SET quantity=excluded.quantity",(uid,dish_id,q))
        db.execute("UPDATE users SET revision=revision+1 WHERE id=?",(uid,))
        cart=cart_for(db,uid); assert_cart_safe(db,uid,cart)
        return cart
def clear(uid):
    with connection(True) as db:
        db.execute("DELETE FROM cart WHERE user_id=?",(uid,)); db.execute("DELETE FROM constraints WHERE user_id=?",(uid,)); db.execute("UPDATE users SET revision=revision+1 WHERE id=?",(uid,))
        return cart_for(db,uid)
def swap(uid,old_dish_id,new_dish_id):
    if old_dish_id==new_dish_id: return view(uid)
    with connection(True) as db:
        old=db.execute("SELECT quantity FROM cart WHERE user_id=? AND dish_id=?",(uid,old_dish_id)).fetchone()
        if not old or new_dish_id not in DISHES: raise RuleError("Unknown replacement or cart item.")
        existing=db.execute("SELECT quantity FROM cart WHERE user_id=? AND dish_id=?",(uid,new_dish_id)).fetchone()
        q=old["quantity"]+(existing["quantity"] if existing else 0)
        if q>50: raise RuleError("Quantity too high.")
        db.execute("DELETE FROM cart WHERE user_id=? AND dish_id=?",(uid,old_dish_id))
        db.execute("INSERT INTO cart VALUES(?,?,?) ON CONFLICT(user_id,dish_id) DO UPDATE SET quantity=excluded.quantity",(uid,new_dish_id,q))
        db.execute("UPDATE users SET revision=revision+1 WHERE id=?",(uid,))
        cart=cart_for(db,uid); assert_cart_safe(db,uid,cart); return cart
def preview(uid):
    with connection(True) as db:
        cart=cart_for(db,uid); assert_cart_safe(db,uid,cart)
        if not cart.items: raise RuleError("Cart is empty.")
        token=secrets.token_urlsafe(32); expires=time.time()+300
        # One outstanding confirmation per user.
        db.execute("DELETE FROM confirmations WHERE user_id=?",(uid,))
        db.execute("INSERT INTO confirmations(digest,user_id,revision,total,expires) VALUES(?,?,?,?,?)",(digest(token),uid,cart.revision,cart.total,expires))
        return Preview(confirmation_id=token,expires_at=expires,requires_second_confirmation=cart.total>2000,cart=cart)
def check_confirmation(db,uid,token):
    row=db.execute("SELECT * FROM confirmations WHERE digest=? AND user_id=?",(digest(token),uid)).fetchone()
    cart=cart_for(db,uid)
    if not row or row["used"] or row["expires"]<=time.time() or row["revision"]!=cart.revision or row["total"]!=cart.total:
        raise RuleError("Confirmation missing, expired, used, or cart changed. Preview again.")
    assert_cart_safe(db,uid,cart)
    return row,cart
def confirm_large(uid,confirmation_id):
    with connection(True) as db:
        row,cart=check_confirmation(db,uid,confirmation_id)
        if cart.total<=2000: raise RuleError("Second confirmation is not needed.")
        token=secrets.token_urlsafe(32)
        db.execute("UPDATE confirmations SET approval=? WHERE digest=?",(digest(token),row["digest"]))
        return Approval(approval_id=token)
def place(uid,confirmation_id,approval_id=None):
    with connection(True) as db:
        row,cart=check_confirmation(db,uid,confirmation_id)
        if cart.total>2000 and (not approval_id or not row["approval"] or not hmac.compare_digest(digest(approval_id),row["approval"])):
            raise RuleError("Orders above ₹2,000 require a second confirmation.")
        order=Order(id=secrets.token_hex(12),status="PLACED",total=cart.total,items=cart.items,placed_at=time.time(),eta_minutes=cart.eta_minutes)
        db.execute("INSERT INTO orders(id,user_id,snapshot) VALUES(?,?,?)",(order.id,uid,order.model_dump_json()))
        db.execute("UPDATE confirmations SET used=1 WHERE digest=?",(row["digest"],))
        db.execute("DELETE FROM cart WHERE user_id=?",(uid,))
        db.execute("DELETE FROM constraints WHERE user_id=?",(uid,))
        db.execute("UPDATE users SET revision=revision+1 WHERE id=?",(uid,))
        return order
def current_order(row):
    order=Order.model_validate_json(row["snapshot"])
    if row["cancelled"]: return order.model_copy(update={"status":"CANCELLED"})
    step=min(4,int((time.time()-order.placed_at)//8))
    return order.model_copy(update={"status":["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"][max(0,step)]})
def track(uid,order_id):
    with connection() as db:
        row=db.execute("SELECT * FROM orders WHERE id=? AND user_id=?",(order_id,uid)).fetchone()
        if not row: raise RuleError("Order not found.")
        return current_order(row)
def cancel(uid,order_id):
    with connection(True) as db:
        row=db.execute("SELECT * FROM orders WHERE id=? AND user_id=?",(order_id,uid)).fetchone()
        if not row: raise RuleError("Order not found.")
        status=current_order(row).status
        if status not in {"PLACED","ACCEPTED"}: raise RuleError("Order can only be cancelled before preparation.")
        db.execute("UPDATE orders SET cancelled=1 WHERE id=?",(order_id,))
        return current_order(db.execute("SELECT * FROM orders WHERE id=?",(order_id,)).fetchone())
def past_orders(uid):
    with connection() as db: return [current_order(row) for row in db.execute("SELECT * FROM orders WHERE user_id=? ORDER BY rowid DESC LIMIT 10",(uid,))]
def state_get(uid):
    with connection() as db:
        r=db.execute("SELECT state FROM agent_state WHERE user_id=?",(uid,)).fetchone()
        return json.loads(r["state"]) if r else {"messages":[],"pending":None}
def state_set(uid,state):
    with connection(True) as db: db.execute("INSERT INTO agent_state VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET state=excluded.state",(uid,json.dumps(state)))


def reorder(uid, order_id):
    """Restore a past meal at current prices, rolling back the entire cart on conflict."""
    order = track(uid, order_id)
    with connection(True) as db:
        if cart_for(db, uid).items:
            raise RuleError("Empty your cart before adding a previous order.")
        for line in order.items:
            dish = DISHES.get(line.dish.id)
            if not dish or dish.name != line.dish.name or dish.restaurant_id != line.dish.restaurant_id:
                raise RuleError(f"{line.dish.name} is no longer available.")
            db.execute("INSERT INTO cart VALUES(?,?,?)", (uid, dish.id, line.quantity))
        db.execute("UPDATE users SET revision=revision+1 WHERE id=?", (uid,))
        cart = cart_for(db, uid)
        assert_cart_safe(db, uid, cart)
        return cart
