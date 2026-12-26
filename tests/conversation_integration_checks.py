"""Real HTTP + MCP-backed chat workflow on an isolated local server. Creates simulated orders."""
import os, json
import httpx

BASE=os.getenv("BASE_URL","http://127.0.0.1:8000")
def main():
    with httpx.Client(base_url=BASE,timeout=30,trust_env=False) as web:
        def account(budget):
            r=web.post("/api/eval/token",json={"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":budget})
            r.raise_for_status()
            return {"Authorization":"Bearer "+r.json()["token"]}
        def req(h,method,path,**kwargs):
            r=web.request(method,path,headers=h,**kwargs)
            r.raise_for_status()
            return r.json()
        def chat(h,message):
            r=web.post("/api/chat",headers=h,json={"message":message});r.raise_for_status()
            events=[json.loads(line) for line in r.text.splitlines() if line]
            assert not any(e["type"]=="error" for e in events),message
            assert next(e for e in events if e["type"]=="metrics")["provider_requests"]==0,message
            return events
        def kind(events,name):
            return next((e for e in events if e["type"]==name),None)
        h=account(3000); other=account(100)
        assert all(d["price"]<=100 for r in req(other,"GET","/api/restaurants") for d in r["matching_dishes"])
        print("PASS: discovery respects authenticated spending cap")
        e=chat(h,"masala dosa for two")
        card=kind(e,"recommendations")["cards"][0]
        assert card["quantity"]==2
        assert not req(h,"GET","/api/cart")["items"]
        print("PASS: group recommendation shows serving count without a mutation")
        chat(h,"Add the first dish to my cart and show me the total.")
        cart=req(h,"GET","/api/cart")
        assert len(cart["items"])==1 and cart["items"][0]["quantity"]==2
        assert cart["items"][0]["dish"]["id"]==card["dish"]["id"]
        assert cart["total"]==card["dish"]["price"]*2
        assert not req(h,"GET","/api/orders")
        print("PASS: ordinal reference adds exact dish and group quantity")
        chat(h,"add first dish")
        assert req(h,"GET","/api/cart")==cart
        print("PASS: exhausted reference does not repeat a cart write")
        assert kind(chat(h,"review order"),"preview")
        assert not req(h,"GET","/api/orders")
        o=kind(chat(h,"yes"),"order")["order"]
        oid=o["id"]
        print("PASS: explicit preview and confirmation required")
        assert not kind(chat(other,"track order "+oid),"tracking")
        assert not kind(chat(other,"cancel order "+oid),"cancel_review")
        print("PASS: cross-user order ID cannot be tracked or cancelled")
        assert kind(chat(h,"track my order"),"tracking")["order"]["id"]==oid
        assert kind(chat(h,"cancel my order"),"cancel_review")["order"]["id"]==oid
        assert req(h,"GET","/api/orders/"+oid)["status"]!="CANCELLED"
        assert not kind(chat(h,"yes"),"tracking")
        assert req(h,"GET","/api/orders/"+oid)["status"]!="CANCELLED"
        print("PASS: cancellation requires explicit cancellation confirmation")
        assert kind(chat(h,"cancel my order"),"cancel_review")
        cancelled=kind(chat(h,"confirm cancellation"),"tracking")["order"]
        assert cancelled["status"]=="CANCELLED" and cancelled["id"]==oid
        assert not kind(chat(h,"confirm cancellation"),"tracking")
        print("PASS: cancellation confirmed once, replay blocked")
        assert "Cancelled" in "".join(e["text"] for e in chat(h,"order history") if e["type"]=="delta")
        print("PASS: chat history reflects final status")
        assert not req(other,"GET","/api/orders")
        print("PASS: isolated user history")
        bilingual=account(500)
        e=chat(bilingual,"Mujhe 300 rupaye ke andar veg khana chahiye")
        options=kind(e,"recommendations")["cards"]
        assert options and all(c["dish"]["price"]<300 for c in options)
        chat(bilingual,"pehla option add karo")
        cart=req(bilingual,"GET","/api/cart")
        assert cart["items"][0]["dish"]["id"]==options[0]["dish"]["id"] and cart["total"]<300
        print("PASS: supported Hinglish budget and selection flow")
if __name__=="__main__":
    main()
