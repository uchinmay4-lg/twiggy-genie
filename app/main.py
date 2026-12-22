import asyncio, json, os
from contextlib import asynccontextmanager
from typing import Annotated
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware
from . import domain as d
from .mcp_server import mcp
from .agent import LOCKS, chat, event, API_BASE, API_KEY, MODEL

mcp_app=mcp.streamable_http_app()
@asynccontextmanager
async def lifespan(app):
    d.init()
    async with mcp.session_manager.run():
        yield
app=FastAPI(title="Twiggy Genie",version="0.1.0",lifespan=lifespan)

class MCPAuth(BaseHTTPMiddleware):
    async def dispatch(self,request,call_next):
        if request.url.path.rstrip("/") == "/mcp":
            a=request.headers.get("authorization","")
            try:
                if not a.lower().startswith("bearer "): raise d.RuleError("Bearer token required")
                d.authenticate(a[7:])
            except d.RuleError as e:
                return JSONResponse({"error":str(e)},status_code=401,headers={"WWW-Authenticate":"Bearer"})
        return await call_next(request)
app.add_middleware(MCPAuth)
def auth(authorization):
    try:
        if not authorization or not authorization.lower().startswith("bearer "): raise d.RuleError("Bearer token required")
        return d.authenticate(authorization[7:]),authorization[7:]
    except d.RuleError as e: raise HTTPException(401,str(e)) from e
@app.exception_handler(d.RuleError)
async def rule_error(request,exc): return JSONResponse({"detail":str(exc)},status_code=400)

class Signup(BaseModel):
    email:str=Field(min_length=5,max_length=254,pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password:str=Field(min_length=10,max_length=128)
    profile:d.Profile
class Login(BaseModel):
    email:str=Field(max_length=254)
    password:str=Field(max_length=128)
class Message(BaseModel):
    message:str=Field(min_length=1,max_length=2000)
class Confirmation(BaseModel):
    confirmation_id:str=Field(min_length=1,max_length=256)
    approval_id:str|None=Field(default=None,max_length=256)
class CartEdit(BaseModel):
    dish_id:str
    quantity:int=Field(ge=0,le=50)

@app.get("/health")
def health(): return {"status":"ok","catalog":os.path.basename(d.DATA),"restaurants":len(d.RESTAURANTS),"dishes":len(d.DISHES),"agent_mode":"llm" if API_BASE and API_KEY and MODEL else "demo"}
@app.post("/api/signup")
def signup(a:Signup): return {"token":d.create_user(a.profile,a.email,a.password)}
@app.post("/api/login")
def login(a:Login): return {"token":d.login(a.email,a.password)}
@app.post("/api/eval/token")
def eval_token(profile:d.Profile):
    if os.getenv("ENABLE_EVAL_TOKEN","true").lower()!="true": raise HTTPException(404)
    return {"token":d.create_user(profile)}
@app.get("/api/profile")
def profile(authorization:Annotated[str|None,Header()]=None): return d.get_profile(auth(authorization)[0])
@app.put("/api/profile")
def edit_profile(p:d.Profile,authorization:Annotated[str|None,Header()]=None): return d.set_profile(auth(authorization)[0],p)
@app.get("/api/restaurants")
def restaurants(cuisine:str|None=None,veg:bool|None=None,max_price:int|None=None,min_rating:float|None=None,max_eta:int|None=None,query:str|None=None,authorization:Annotated[str|None,Header()]=None):
    return d.menu_filter(auth(authorization)[0],cuisine=cuisine,veg=veg,max_price=max_price,min_rating=min_rating,max_eta=max_eta,query=query)
@app.get("/api/restaurants/{restaurant_id}/menu")
def menu(restaurant_id:str,authorization:Annotated[str|None,Header()]=None):
    hits=d.menu_filter(auth(authorization)[0],restaurant_id=restaurant_id)
    return hits[0].matching_dishes if hits else []
@app.get("/api/cart")
def cart(authorization:Annotated[str|None,Header()]=None): return d.view(auth(authorization)[0])
@app.put("/api/cart")
def update_cart(body:CartEdit,authorization:Annotated[str|None,Header()]=None): return d.modify(auth(authorization)[0],body.dish_id,body.quantity)
@app.post("/api/orders/preview")
def preview(authorization:Annotated[str|None,Header()]=None): return d.preview(auth(authorization)[0])
@app.post("/api/orders/confirm-large")
def confirm_large(body:Confirmation,authorization:Annotated[str|None,Header()]=None): return d.confirm_large(auth(authorization)[0],body.confirmation_id)
@app.post("/api/orders/place")
def place(body:Confirmation,authorization:Annotated[str|None,Header()]=None): return d.place(auth(authorization)[0],body.confirmation_id,body.approval_id)
@app.get("/api/orders")
def orders(authorization:Annotated[str|None,Header()]=None): return d.past_orders(auth(authorization)[0])
@app.get("/api/orders/{order_id}")
def order(order_id:str,authorization:Annotated[str|None,Header()]=None): return d.track(auth(authorization)[0],order_id)
@app.get("/api/orders/{order_id}/events")
def order_events(order_id:str,authorization:Annotated[str|None,Header()]=None):
    uid,_=auth(authorization); d.track(uid,order_id)
    async def stream():
        last=None
        while True:
            o=d.track(uid,order_id)
            if o.status!=last:
                yield "data: "+o.model_dump_json()+"\n\n"
                last=o.status
            if o.status in {"DELIVERED","CANCELLED"}: break
            await asyncio.sleep(1)
    return StreamingResponse(stream(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
@app.post("/api/orders/{order_id}/cancel")
def cancel(order_id:str,authorization:Annotated[str|None,Header()]=None): return d.cancel(auth(authorization)[0],order_id)
@app.post("/api/orders/{order_id}/reorder")
def reorder(order_id:str,authorization:Annotated[str|None,Header()]=None):
    return d.reorder(auth(authorization)[0],order_id)
@app.post("/api/chat/reset")
async def reset_chat(authorization:Annotated[str|None,Header()]=None):
    uid = auth(authorization)[0]
    async with LOCKS[uid]:
        d.state_set(uid, {})
    return {"ok": True}

@app.post("/api/chat")
def agent(body:Message,authorization:Annotated[str|None,Header()]=None):
    uid,token=auth(authorization)
    async def stream():
        try:
            async for line in chat(uid,token,body.message): yield line
        except Exception:
            # Avoid leaking provider errors, bearer tokens, or internals to the client.
            yield event("error",message="Agent request failed. Check server logs and model configuration; no new confirmation was granted.")
    return StreamingResponse(stream(),media_type="application/x-ndjson",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
@app.get("/")
def index(): return FileResponse(d.ROOT/"static"/"index.html")
app.mount("/static",StaticFiles(directory=d.ROOT/"static"),name="static")
app.mount("/",mcp_app)
