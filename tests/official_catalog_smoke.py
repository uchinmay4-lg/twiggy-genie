"""Official-data smoke test using real MCP Streamable HTTP (not an LLM intent eval)."""
import os, asyncio, json
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
BASE=os.getenv("BASE_URL","http://127.0.0.1:8000")
async def main():
    async with httpx.AsyncClient(trust_env=False) as web:
        h=(await web.get(BASE+"/health")).json()
        assert h["restaurants"]==120 and h["dishes"]==3000 and h["catalog"]=="official.json"
        print("PASS: 120 official restaurants and 3,000 dishes loaded")
        token=(await web.post(BASE+"/api/eval/token",json={"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":500})).json()["token"]
        async with streamablehttp_client(BASE+"/mcp",headers={"Authorization":"Bearer "+token}) as (read,write,_):
            async with ClientSession(read,write) as s:
                await s.initialize()
                async def call(name,args=None,err=False):
                    r=await s.call_tool(name,args or {})
                    assert bool(r.isError)==err,(name,r.content)
                    return None if err else r.structuredContent.get("result",r.structuredContent)
                menu=await call("get_menu",{"restaurant_id":"R001"})
                assert any(d["id"]=="D0001" and d["price"]==343 and d["spice_level"]==4 for d in menu)
                print("PASS: get_menu R001 preserves D0001, exact price and spice level")
                results=await call("search_restaurants",{"max_price":300})
                assert results and all(x["city"]=="Bengaluru" and x["is_open"] for x in results)
                assert all(d["price"]<=300 and d["diet"] in {"veg","jain"} and "peanut" not in d["allergens"] for x in results for d in x["matching_dishes"])
                assert "description" not in json.dumps(results)
                print("PASS: search filters and no untrusted restaurant descriptions")
                cart=await call("add_to_cart",{"dish_id":"D0001"})
                assert cart["total"]==343
                print("PASS: add_to_cart D0001")
                p=await call("preview_order")
                assert p["cart"]["total"]==343 and p["confirmation_id"]
                await call("place_order",{"confirmation_id":"fake"},True)
                orders=(await web.get(BASE+"/api/orders",headers={"Authorization":"Bearer "+token})).json()
                assert orders==[]
                print("PASS: valid preview, fake confirmation blocked, no premature order")
                order=await call("place_order",{"confirmation_id":p["confirmation_id"]})
                assert order["total"]==343
                print("PASS: valid confirmation places the correct official dish")
asyncio.run(main())
