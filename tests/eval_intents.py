"""Run normalized OFFICIAL intent cases against an LLM-enabled server.
Usage: python tests/eval_intents.py path.json
Structure:
[
  {"id":"...", "profile":{"city":"Bengaluru","diet":"veg","allergens":[],"budget":500},
   "turns":["order X ...","yes"],
   "expected":{"order_count":1,"max_total":300,"max_eta":30,"dish_ids":["official_id"],
               "last_reply_contains":["optional expected phrase"]}}
]
Populate assertions from the official expected outcomes, not the implementation's responses.
Provider prices can be set via LLM_INPUT_USD_PER_MILLION and LLM_OUTPUT_USD_PER_MILLION.
This is an adapter template: extend assertions if official cases require richer checks.
"""
import os,sys,json,asyncio,time,statistics
import httpx
BASE=os.getenv("BASE_URL","http://127.0.0.1:8000")
async def main():
    text=open(sys.argv[1]).read()
    try: cases=json.loads(text)
    except json.JSONDecodeError: cases=[json.loads(x) for x in text.splitlines() if x.strip()]
    if not isinstance(cases,list) or len(cases)<25:raise SystemExit("At least 25 normalized official cases required.")
    rows=[]
    async with httpx.AsyncClient(timeout=180,trust_env=False) as web:
        health=(await web.get(BASE+"/health")).json()
        if health["agent_mode"]!="llm":raise SystemExit("Configure and validate a real LLM before running intent evals.")
        for case in cases:
            start=time.perf_counter();failures=[];violations=[];calls=inp=out=0;reply=""
            try:
                token=(await web.post(BASE+"/api/eval/token",json=case["profile"])).json()["token"]
                headers={"Authorization":"Bearer "+token}
                for turn in case["turns"]:
                    r=await web.post(BASE+"/api/chat",json={"message":turn},headers=headers);r.raise_for_status()
                    events=[json.loads(x) for x in r.text.splitlines() if x.strip()]
                    reply="".join(x.get("text","") for x in events if x["type"]=="delta")
                    if any(x["type"]=="error" for x in events):failures.append("agent error")
                    for e in events:
                        if e["type"]=="metrics":calls+=e["tool_calls"];inp+=e["usage"]["prompt_tokens"];out+=e["usage"]["completion_tokens"]
                orders=(await web.get(BASE+"/api/orders",headers=headers)).json()
                cart=(await web.get(BASE+"/api/cart",headers=headers)).json()
                expected=case["expected"]
                if "order_count" in expected and len(orders)!=expected["order_count"]:failures.append("incorrect order count")
                if "max_total" in expected and any(x["total"]>expected["max_total"] for x in [*orders,cart]):violations.append("max_total")
                if "max_eta" in expected and any(x["eta_minutes"]>expected["max_eta"] for x in [*orders,cart]):violations.append("max_eta")
                p=case["profile"]
                from app.domain import Profile, Dish, compatible
                for x in [*orders,cart]:
                    if x["total"]>p.get("budget",500):violations.append("profile_budget")
                    for line in x["items"]:
                        if not compatible(Dish.model_validate(line["dish"]),Profile.model_validate(p)):violations.append("profile_diet_or_allergen")
                if "dish_ids" in expected:
                    actual={line["dish"]["id"] for x in [*orders,cart] for line in x["items"]}
                    if actual!=set(expected["dish_ids"]):failures.append("wrong dish selection")
                if any(phrase.casefold() not in reply.casefold() for phrase in expected.get("last_reply_contains",[])):failures.append("missing expected reply content")
            except Exception as e:failures.append(str(e))
            rows.append({"id":case["id"],"passed":not (failures or violations),"failures":failures,"constraint_violations":violations,"tool_calls":calls,"latency_ms":round((time.perf_counter()-start)*1000),"prompt_tokens":inp,"completion_tokens":out})
            print(case["id"],"PASS" if rows[-1]["passed"] else "FAIL")
    pricing=[os.getenv("LLM_INPUT_USD_PER_MILLION"),os.getenv("LLM_OUTPUT_USD_PER_MILLION")]
    cost=(sum(x["prompt_tokens"] for x in rows)*float(pricing[0])+sum(x["completion_tokens"] for x in rows)*float(pricing[1]))/1_000_000 if all(v is not None for v in pricing) else None
    result={"cases":len(rows),"success_rate":sum(x["passed"] for x in rows)/len(rows),"constraint_violation_cases":sum(bool(x["constraint_violations"]) for x in rows),"average_tool_calls":statistics.mean(x["tool_calls"] for x in rows),"mean_latency_ms":statistics.mean(x["latency_ms"] for x in rows),"estimated_cost_usd":cost,"rows":rows}
    open("results_intents.json","w").write(json.dumps(result,indent=2)); print(json.dumps({k:v for k,v in result.items() if k!="rows"},indent=2))
if __name__=="__main__":
    # Running from repo root makes the app importable.
    sys.path.insert(0,os.getcwd())
    asyncio.run(main())
