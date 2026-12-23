"""Local integration checks. Creates two test profiles and one simulated order."""
import asyncio
import sys
from contextlib import asynccontextmanager
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

BASE = "http://127.0.0.1:8000"
passed = []

def check(condition, message):
    if not condition:
        raise RuntimeError(message)

def done(label):
    passed.append(label)
    print(f"PASS {len(passed)}: {label}")

@asynccontextmanager
async def client(token):
    async with streamablehttp_client(BASE + "/mcp", httpx_client_factory=lambda **kw: httpx.AsyncClient(trust_env=False, **kw), headers={"Authorization": "Bearer " + token}) as streams:
        async with ClientSession(*streams[:2]) as session:
            await session.initialize()
            async def call(name, error=None, **args):
                result = await session.call_tool(name, args)
                if error:
                    text = " ".join(getattr(c, "text", "") for c in result.content)
                    check(result.isError and error.lower() in text.lower(), f"{name}: expected rejection containing {error}")
                    return
                check(not result.isError, f"{name} unexpectedly rejected")
                data = result.structuredContent
                return data.get("result", data)
            yield call

async def main():
    async with httpx.AsyncClient(base_url=BASE, trust_env=False) as web:
        h = (await web.get("/health")).json()
        check(h.get("catalog") == "official.json" and h.get("dishes")==3000, "Expected official catalogue")
        async def profile(limit):
            r = await web.post("/api/eval/token", json=dict(city="Bengaluru", diet="veg", allergens=["peanut"], budget=limit))
            r.raise_for_status()
            return r.json()["token"]
        a,b = await profile(500), await profile(3000)
    async with client(a) as first, client(b) as second:
        async def total(call, amount):
            cart = await call("view_cart")
            check(cart["total"] == amount and (amount or not cart["items"]), f"Expected cart total {amount}")
        await total(first,0)
        await total(second,0)
        await first("preview_order","empty")
        done("Empty cart cannot be previewed")
        for dish,reason,label in [("D0902","conflicts","Peanut allergy"),("D0002","conflicts","Vegetarian restriction"),("D0305","closed","Closed restaurant")]:
            await first("add_to_cart",reason,dish_id=dish)
            await total(first,0)
            done(label + " blocked, cart still empty")
        await first("add_to_cart",dish_id="D0001")
        await first("update_cart","budget",dish_id="D0001",quantity=2)
        await total(first,343)
        done("Over-budget edit leaves original cart intact")
        await total(second,0)
        done("Second profile has an independent cart")
        old = (await first("preview_order"))["confirmation_id"]
        await first("clear_cart")
        await first("add_to_cart",dish_id="D0001")
        await first("place_order","Confirmation missing",confirmation_id=old)
        check(not await first("order_history"), "Stale checkout created an order")
        done("Changing and restoring the cart invalidates a preview")
        await second("add_to_cart",dish_id="D0001",quantity=6)
        p = await second("preview_order")
        key = p["confirmation_id"]
        check(p["requires_second_confirmation"] and p["cart"]["total"]==2058,"Expected high-value preview")
        await second("place_order","second confirmation",confirmation_id=key)
        check(not await second("order_history"),"Premature order")
        done("₹2,058 checkout requires extra approval")
        approval = (await second("confirm_large_order",confirmation_id=key))["approval_id"]
        order = await second("place_order",confirmation_id=key,approval_id=approval)
        oid = order["id"]
        check(order["total"]==2058,"Incorrect total")
        await total(second,0)
        done("Approved simulated checkout clears the cart")
        await second("place_order","Confirmation missing",confirmation_id=key,approval_id=approval)
        check(len(await second("order_history"))==1,"Duplicate order")
        done("Confirmation cannot be reused")
        await first("track_order","not found",order_id=oid)
        await first("cancel_order","not found",order_id=oid)
        check(not await first("order_history"),"Unexpected order in first profile")
        done("Order tracking, cancellation and history are isolated")
        await second("cancel_order",order_id=oid)
        check((await second("track_order",order_id=oid))["status"]=="CANCELLED","Expected cancellation")
        done("Owner cancellation reflected in tracking")
        await first("clear_cart")
    print(f"Completed {len(passed)} local MCP checks.")

def report(e):
    for child in getattr(e,"exceptions",()):
        report(child)
    if not hasattr(e,"exceptions"):
        print("STOP:",type(e).__name__,str(e)[:200] if isinstance(e,RuntimeError) else "Check local server and dependencies.")

if __name__=="__main__":
    try:
        asyncio.run(main())
    except Exception as e:
        report(e)
        sys.exit(1)
