import asyncio,httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
async def main():
 async with httpx.AsyncClient(trust_env=False) as c:
  r=await c.post('http://127.0.0.1:8000/api/eval/token',json={'city':'Bengaluru','diet':'veg','allergens':['peanut'],'budget':500})
  print('token',r.status_code); t=r.json()['token']
 async with streamablehttp_client('http://127.0.0.1:8000/mcp',headers={'Authorization':'Bearer '+t}) as (read,write,_):
  async with ClientSession(read,write) as s:
   await s.initialize(); print([i.name for i in (await s.list_tools()).tools])
   for n,a in [('get_profile',{}),('search_restaurants',{'max_price':300}),('add_to_cart',{'dish_id':'d111'}),('preview_order',{})]:
    x=await s.call_tool(n,a); print(n, x.isError, str(x.structuredContent or x.content)[:500])
 async with httpx.AsyncClient(trust_env=False) as c:
  r=await c.post('http://127.0.0.1:8000/api/chat',headers={'Authorization':'Bearer '+t},json={'message':'preview'}); print(r.status_code,r.text[:1500])
asyncio.run(main())
