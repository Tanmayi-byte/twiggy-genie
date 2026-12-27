import json, os, uuid, secrets, math, re, asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

ROOT=Path(__file__).resolve().parent.parent
DATA=ROOT/"dataset_raw"/"twiggy_genie_v1"
restaurants={x["id"]:x for x in json.load(open(DATA/"restaurants.json",encoding="utf-8"))}
dishes={x["id"]:x for x in json.load(open(DATA/"dishes.json",encoding="utf-8"))}
users={}; carts={}; orders={}; confirmations={}
app=FastAPI(title="Twiggy Genie Commerce API", version="1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://twiggy-genie-1-s0g5.onrender.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class Profile(BaseModel):
    diet:str="veg"
    allergens:list[str]=[]
    city:str="Bengaluru"
    budget:int=500
    address:str=""

class AddItem(BaseModel):
    dish_id:str
    quantity:int=Field(1,ge=1,le=30)

class Preview(BaseModel):
    pass

def current_user(authorization):
    if not authorization: raise HTTPException(401,"Bearer token required")
    token=authorization.replace("Bearer ","").strip()
    if token not in users: raise HTTPException(401,"Invalid token")
    return users[token]

def allowed(d,user):
    diet=user["diet"]
    if diet=="veg" and d["veg_type"]!="veg": return False
    if diet=="jain" and (d["veg_type"]!="veg" or not d["jain_friendly"]): return False
    if diet=="eggetarian" and d["veg_type"]=="nonveg": return False
    if set(a.lower() for a in d.get("allergens",[])) & set(a.lower() for a in user["allergens"]): return False
    return True

def cart_for(uid): return carts.setdefault(uid,[])
def cart_total(items): return sum(dishes[x["dish_id"]]["price"]*x["quantity"] for x in items)

@app.get("/")
def home(): return {"app":"Twiggy Genie","status":"running","docs":"/docs","mcp":"/mcp"}

@app.post("/api/eval/token")
def eval_token(profile:Profile):
    token=secrets.token_urlsafe(32); users[token]=profile.model_dump()|{"id":str(uuid.uuid4())}
    carts[users[token]["id"]]=[]
    return {"token":token}

@app.post("/api/auth/signup")
def signup(profile:Profile):
    token=secrets.token_urlsafe(32); users[token]=profile.model_dump()|{"id":str(uuid.uuid4())}
    carts[users[token]["id"]]=[]
    return {"token":token,"profile":users[token]}

@app.get("/api/profile")
def get_profile(authorization:Optional[str]=Header(None)):
    return current_user(authorization)

@app.put("/api/profile")
def update_profile(profile:Profile,authorization:Optional[str]=Header(None)):
    u=current_user(authorization); u.update(profile.model_dump()); return u

@app.get("/api/restaurants")
def search_restaurants(city:Optional[str]=None,cuisine:Optional[str]=None,min_rating:float=0,open_only:bool=True,authorization:Optional[str]=Header(None)):
    u=current_user(authorization)
    city=city or u["city"]
    result=[]
    for r in restaurants.values():
        if city.lower()!=r["city"].lower(): continue
        if cuisine and cuisine.lower() not in r["cuisine"].lower(): continue
        if r["rating"]<min_rating or (open_only and not r["is_open"]): continue
        result.append({**r,"menu_count":sum(1 for d in dishes.values() if d["restaurant_id"]==r["id"])})
    return result

@app.get("/api/restaurants/{rid}/menu")
def get_menu(rid:str,authorization:Optional[str]=Header(None)):
    u=current_user(authorization)
    if rid not in restaurants: raise HTTPException(404,"Restaurant not found")
    return {"restaurant":restaurants[rid],"dishes":[d for d in dishes.values() if d["restaurant_id"]==rid and allowed(d,u)]}

@app.get("/api/dishes/search")
def search_dishes(q:str="",max_price:Optional[int]=None,spice_min:int=1,authorization:Optional[str]=Header(None)):
    u=current_user(authorization); out=[]
    for d in dishes.values():
        r=restaurants[d["restaurant_id"]]
        if r["city"].lower()!=u["city"].lower() or not r["is_open"] or not allowed(d,u): continue
        if q and q.lower() not in d["name"].lower() and q.lower() not in r["cuisine"].lower(): continue
        if max_price is not None and d["price"]>max_price: continue
        if d["spice_level"]<spice_min: continue
        out.append({"dish":d,"restaurant":r["name"],"eta_minutes":d["prep_minutes"]+15})
    return out[:100]

@app.post("/api/cart/items")
def add_to_cart(body:AddItem,authorization:Optional[str]=Header(None)):
    u=current_user(authorization); uid=u["id"]
    d=dishes.get(body.dish_id)
    if not d: raise HTTPException(404,"Dish not found")
    if not allowed(d,u): raise HTTPException(403,"GUARDRAIL: dish violates diet or allergen profile")
    r=restaurants[d["restaurant_id"]]
    if not r["is_open"]: raise HTTPException(409,"Restaurant is closed")
    cart=cart_for(uid)
    if cart and dishes[cart[0]["dish_id"]]["restaurant_id"]!=d["restaurant_id"]: raise HTTPException(409,"One restaurant per cart. Clear cart before switching.")
    existing=next((x for x in cart if x["dish_id"]==d["id"]),None)
    if existing: existing["quantity"]+=body.quantity
    else: cart.append({"dish_id":d["id"],"quantity":body.quantity})
    return view_cart_data(uid)

def view_cart_data(uid):
    items=[]
    for x in cart_for(uid):
        d=dishes[x["dish_id"]]; items.append({"dish":d,"quantity":x["quantity"],"subtotal":d["price"]*x["quantity"]})
    return {"items":items,"total":cart_total(cart_for(uid))}
@app.get("/api/cart")
def view_cart(authorization:Optional[str]=Header(None)):
    u=current_user(authorization); return view_cart_data(u["id"])

@app.delete("/api/cart")
def clear_cart(authorization:Optional[str]=Header(None)):
    u=current_user(authorization); carts[u["id"]]=[]; return {"ok":True}

@app.post("/api/orders/preview")
def preview_order(authorization:Optional[str]=Header(None)):
    u=current_user(authorization); uid=u["id"]; cart=cart_for(uid)
    if not cart: raise HTTPException(400,"Cart is empty")
    total=cart_total(cart)
    if total>2000: raise HTTPException(409,"Order exceeds ₹2,000. Explicit additional approval required.")
    r=restaurants[dishes[cart[0]["dish_id"]]["restaurant_id"]]
    if not r["is_open"]: raise HTTPException(409,"Restaurant is closed")
    cid=secrets.token_urlsafe(20)
    confirmations[cid]={"uid":uid,"total":total,"expires":datetime.now(timezone.utc)+timedelta(minutes=5),"used":False}
    return {"confirmation_id":cid,"expires_in_seconds":300,"cart":view_cart_data(uid),"restaurant":r["name"],"message":"Review this cart and confirm before placing."}

@app.post("/api/orders/place")
def place_order(payload:dict,authorization:Optional[str]=Header(None)):
    u=current_user(authorization); cid=payload.get("confirmation_id"); c=confirmations.get(cid)
    if not c or c["uid"]!=u["id"] or c["used"] or c["expires"]<datetime.now(timezone.utc): raise HTTPException(403,"Valid unexpired confirmation_id required")
    if cart_total(cart_for(u["id"]))!=c["total"]: raise HTTPException(409,"Cart changed. Preview again.")
    c["used"]=True; oid="TG"+uuid.uuid4().hex[:10].upper()
    orders[oid]={"order_id":oid,"user_id":u["id"],"status":"PLACED","items":cart_for(u["id"]).copy(),"total":c["total"],"created_at":datetime.now(timezone.utc).isoformat()}
    carts[u["id"]]=[]
    return orders[oid]

@app.get("/api/orders/{oid}")
def track_order(oid:str,authorization:Optional[str]=Header(None)):
    u=current_user(authorization); o=orders.get(oid)
    if not o or o["user_id"]!=u["id"]: raise HTTPException(404,"Order not found")
    return o

@app.post("/api/orders/{oid}/cancel")
def cancel_order(oid:str,authorization:Optional[str]=Header(None)):
    u=current_user(authorization); o=orders.get(oid)
    if not o or o["user_id"]!=u["id"]: raise HTTPException(404,"Order not found")
    if o["status"] not in ["PLACED","ACCEPTED"]: raise HTTPException(409,"Order can no longer be cancelled")
    o["status"]="CANCELLED"; return o

@app.on_event("startup")
async def simulator():
    async def loop():
        stages=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]
        while True:
            await asyncio.sleep(20)
            for o in orders.values():
                if o["status"] in stages[:-1]:
                    o["status"]=stages[stages.index(o["status"])+1]
    asyncio.create_task(loop())

# MCP-compatible tool surface is also exposed as authenticated JSON-RPC-style tool calls.
@app.get("/mcp")
def mcp_info():
    return {"name":"twiggy-genie","protocol":"MCP Streamable HTTP SDK endpoint is enabled in mcp_server.py","tools":["search_restaurants","get_menu","add_to_cart","view_cart","preview_order","place_order","track_order","cancel_order"],"note":"Use python mcp_server.py for the official MCP Streamable HTTP server."}

@app.post("/api/assistant")
def assistant(body:dict,authorization:Optional[str]=Header(None)):
    # Safe deterministic assistant fallback; no API key required for demo.
    u=current_user(authorization); msg=body.get("message","").lower()
    if len(msg.strip())<4: return {"reply":"What kind of food are you in the mood for?","needs_clarification":True}
    q=""; 
    for word in ["paneer","dosa","biryani","idli","chicken","pizza","burger","noodles","tikka","thali"]:
        if word in msg: q=word; break
    budget=re.search(r"(?:under|below|within)\\s*₹?\\s*(\\d+)",msg)
    maxp=int(budget.group(1)) if budget else u["budget"]
    spicy=2 if "spicy" in msg else 1
    results=[]
    for d in dishes.values():
        r=restaurants[d["restaurant_id"]]
        if r["city"].lower()!=u["city"].lower() or not r["is_open"] or not allowed(d,u): continue
        if q and q not in d["name"].lower(): continue
        if d["price"]>maxp or d["spice_level"]<spicy: continue
        results.append((d,r))
    results=sorted(results,key=lambda x:(-x[0]["rating"],x[0]["price"]))[:5]
    if not results: return {"reply":"I couldn't find a safe match. Try a different dish or budget.","needs_clarification":True,"suggestions":[]}
    return {"reply":"I found safe options. Choose one and tell me the quantity; I will show a cart preview and wait for your confirmation before ordering.","suggestions":[{"dish":d,"restaurant":r["name"]} for d,r in results],"needs_clarification":False}
