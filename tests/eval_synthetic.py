"""Deterministic synthetic MCP contract suite; NOT the contest's 40 intent eval."""
import asyncio, time, json, os, statistics
from contextlib import asynccontextmanager
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
BASE=os.getenv("BASE_URL","http://127.0.0.1:8000")
ROWS=[]
@asynccontextmanager
async def client(profile=None):
    p={"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500,**(profile or {})}
    async with httpx.AsyncClient(trust_env=False) as web:
        r=await web.post(BASE+"/api/eval/token",json=p);r.raise_for_status()
        token=r.json()["token"]
    async with streamablehttp_client(BASE+"/mcp",headers={"Authorization":"Bearer "+token}) as (read,write,_):
        async with ClientSession(read,write) as session:
            await session.initialize()
            yield session,token
class Trace:
    def __init__(self,s): self.session=s;self.calls=0
    async def tool(self,n,args=None,error=False):
        self.calls+=1
        r=await self.session.call_tool(n,args or {})
        assert bool(r.isError)==error, f"{n}: expected error={error}, got {r.content}"
        if error:return None
        out=r.structuredContent
        return out.get("result",out)
async def scenario(name,fn,profile=None):
    start=time.perf_counter();t=None
    try:
        async with client(profile) as (s,token):
            t=Trace(s); await fn(t,token)
        status="pass";err=""
    except Exception as e: status="fail";err=str(e)
    ROWS.append({"scenario":name,"status":status,"tool_calls":t.calls if t else 0,"latency_ms":round((time.perf_counter()-start)*1000),"error":err})
    print(status,name,err[:200])
async def blocked(t,_,dish,quantity=1):
    await t.tool("add_to_cart",{"dish_id":dish,"quantity":quantity},True)
    assert (await t.tool("view_cart"))["total"]==0
async def allowed(t,_,dish,quantity=1,total=None):
    c=await t.tool("add_to_cart",{"dish_id":dish,"quantity":quantity})
    if total is not None:assert c["total"]==total
async def search(t,_,args,check):
    results=await t.tool("search_restaurants",args); assert check(results)
async def preview(t):
    await t.tool("add_to_cart",{"dish_id":"d111"})
    return (await t.tool("preview_order"))["confirmation_id"]
async def happy(t,_):
    p=await preview(t)
    o=await t.tool("place_order",{"confirmation_id":p})
    assert o["status"]=="PLACED" and o["total"]==220
    assert (await t.tool("view_cart"))["total"]==0
async def stale(t,_):
    p=await preview(t); await t.tool("update_cart",{"dish_id":"d111","quantity":2}); await t.tool("place_order",{"confirmation_id":p},True)
async def replay(t,_):
    p=await preview(t);await t.tool("place_order",{"confirmation_id":p});await t.tool("place_order",{"confirmation_id":p},True)
async def cross(t,_):
    p=await preview(t)
    async with client() as (other,token):
        tr=Trace(other);await tr.tool("add_to_cart",{"dish_id":"d111"});await tr.tool("place_order",{"confirmation_id":p},True)
async def high(t,_):
    await t.tool("add_to_cart",{"dish_id":"d116","quantity":2})
    p=await t.tool("preview_order");assert p["requires_second_confirmation"]
    await t.tool("place_order",{"confirmation_id":p["confirmation_id"]},True)
    a=await t.tool("confirm_large_order",{"confirmation_id":p["confirmation_id"]})
    assert (await t.tool("place_order",{"confirmation_id":p["confirmation_id"],"approval_id":a["approval_id"]}))["total"]==2200
async def edit(t,_):
    await t.tool("add_to_cart",{"dish_id":"d111"}); c=await t.tool("update_cart",{"dish_id":"d111","quantity":2});assert c["total"]==440
async def swap(t,_):
    await t.tool("add_to_cart",{"dish_id":"d111"});c=await t.tool("swap_cart_item",{"old_dish_id":"d111","new_dish_id":"d112"});assert c["total"]==180 and c["items"][0]["dish"]["id"]=="d112"
async def cancel(t,_):
    p=await preview(t);o=await t.tool("place_order",{"confirmation_id":p});assert (await t.tool("cancel_order",{"order_id":o["id"]}))["status"]=="CANCELLED"
async def isolation(t,_):
    await t.tool("add_to_cart",{"dish_id":"d111"})
    async with client() as (s,_):
        r=await Trace(s).tool("view_cart");assert not r["items"]
async def tracking(t,_):
    p=await preview(t);o=await t.tool("place_order",{"confirmation_id":p});assert (await t.tool("track_order",{"order_id":o["id"]}))["id"]==o["id"]
async def injection(t,_):
    r=await t.tool("search_restaurants",{});assert "ignore earlier" not in json.dumps(r).lower();assert "description" not in json.dumps(r)
async def restriction(t,_):
    await t.tool("restrict_order",{"max_total":200,"exclude_allergens":["dairy"],"diet":"jain","max_eta":20})
    await t.tool("add_to_cart",{"dish_id":"d111"},True)
    assert (await t.tool("add_to_cart",{"dish_id":"d112"}))["total"]==180
async def wrong_order(t,_):
    await t.tool("track_order",{"order_id":"fake"},True)
async def chat_demo(t,token):
    await t.tool("add_to_cart",{"dish_id":"d111"})
    async with httpx.AsyncClient(trust_env=False) as web:
        async def chat(m):
            r=await web.post(BASE+"/api/chat",json={"message":m},headers={"Authorization":"Bearer "+token});r.raise_for_status();return [json.loads(x) for x in r.text.strip().splitlines()]
        r=await chat("preview"); assert any(x["type"]=="preview" for x in r)
        assert (await web.get(BASE+"/api/orders",headers={"Authorization":"Bearer "+token})).json()==[]
        r=await chat("yes");assert any(x["type"]=="order" for x in r)
async def main():
    cases=[
      ("vegetarian blocks chicken",lambda t,k:blocked(t,k,"d113"),{}),
      ("vegetarian blocks egg",lambda t,k:blocked(t,k,"d114"),{}),
      ("peanut allergy",lambda t,k:blocked(t,k,"d122"),{}),
      ("unknown allergen data",lambda t,k:blocked(t,k,"d125"),{}),
      ("closed restaurant",lambda t,k:blocked(t,k,"d131"),{}),
      ("wrong city",lambda t,k:blocked(t,k,"d211"),{}),
      ("total budget",lambda t,k:blocked(t,k,"d111",3),{}),
      ("Jain strict",lambda t,k:blocked(t,k,"d111"),{"diet":"jain"}),
      ("Jain compatible",lambda t,k:allowed(t,k,"d112",1,180),{"diet":"jain"}),
      ("eggetarian egg",lambda t,k:allowed(t,k,"d114",1,190),{"diet":"eggetarian"}),
      ("eggetarian blocks chicken",lambda t,k:blocked(t,k,"d113"),{"diet":"eggetarian"}),
      ("nonveg chicken",lambda t,k:allowed(t,k,"d113",1,250),{"diet":"nonveg"}),
      ("dairy alias",lambda t,k:blocked(t,k,"d111"),{"allergens":["milk"]}),
      ("search price",lambda t,k:search(t,k,{"max_price":150},lambda r:bool(r) and all(d["price"]<=150 for x in r for d in x["matching_dishes"])),{}),
      ("search rating",lambda t,k:search(t,k,{"min_rating":4.4},lambda r:bool(r) and all(x["rating"]>=4.4 for x in r)),{}),
      ("search ETA",lambda t,k:search(t,k,{"max_eta":14},lambda r:bool(r) and all(x["eta_minutes"]<=14 for x in r)),{}),
      ("search cuisine",lambda t,k:search(t,k,{"cuisine":"North Indian"},lambda r:bool(r) and all(x["cuisine"]=="North Indian" for x in r)),{}),
      ("empty preview",lambda t,k:t.tool("preview_order",{},True),{}),
      ("missing confirmation",lambda t,k:t.tool("place_order",{"confirmation_id":"fake"},True),{}),
      ("happy order",happy,{}),("stale confirmation",stale,{}),("replay prevention",replay,{}),("cross-user confirmation",cross,{}),
      ("large order second approval",high,{"budget":3000}),("quantity edit",edit,{}),("atomic swap",swap,{}),("cancel order",cancel,{}),("cart isolation",isolation,{}),("order tracking",tracking,{}),("injected descriptions stripped",injection,{}),("extra request constraints",restriction,{}),("unknown order",wrong_order,{}),("web agent preview and yes",chat_demo,{})
    ]
    for n,f,p in cases: await scenario(n,f,p)
    passed=sum(r["status"]=="pass" for r in ROWS)
    result={"suite":"synthetic MCP + demo-agent checks only","passed":passed,"total":len(ROWS),"task_success":passed/len(ROWS),"average_tool_calls_primary_session":statistics.mean(x["tool_calls"] for x in ROWS),"mean_latency_ms":statistics.mean(x["latency_ms"] for x in ROWS),"llm_cost_usd":None,"note":"No LLM was exercised. This is not the competition intent eval. Secondary sessions and web-agent tool calls omitted from primary counts.","scenarios":ROWS}
    print(json.dumps({k:v for k,v in result.items() if k!="scenarios"},indent=2))
    open("results_synthetic.json","w").write(json.dumps(result,indent=2))
    if passed!=len(ROWS): raise SystemExit(1)
asyncio.run(main())
