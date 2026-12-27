import sys, os
sys.path.insert(0,os.path.join(os.path.dirname(__file__),"..","backend"))
from main import app, restaurants, dishes, users, allowed, cart_for, view_cart_data, confirmations, orders, cart_total
from mcp.server.fastmcp import FastMCP
from datetime import datetime, timezone
from fastapi import Request
mcp = FastMCP(
    "Twiggy Genie",
    host="127.0.0.1",
    port=8001
)
# MCP user context is supplied as bearer token in request headers by MCP clients.
def user_from_context():
    try:
        ctx=mcp.get_context()
        req=ctx.request_context.request
        token=req.headers.get("authorization","").replace("Bearer ","").strip()
        if token in users: return users[token]
    except Exception: pass
    raise ValueError("Send Authorization: Bearer <token>")

@mcp.tool()
def search_restaurants(city:str="", cuisine:str="", min_rating:float=0):
    """Search open restaurants in the user's city."""
    u=user_from_context(); city=city or u["city"]
    return [r for r in restaurants.values() if r["city"].lower()==city.lower() and r["is_open"] and r["rating"]>=min_rating and (not cuisine or cuisine.lower() in r["cuisine"].lower())]

@mcp.tool()
def get_menu(restaurant_id:str):
    """Get menu items safe for the authenticated user's diet and allergens."""
    u=user_from_context()
    if restaurant_id not in restaurants: raise ValueError("Restaurant not found")
    return [d for d in dishes.values() if d["restaurant_id"]==restaurant_id and allowed(d,u)]

@mcp.tool()
def add_to_cart(dish_id:str, quantity:int=1):
    """Add a dish only if it satisfies the user's diet and allergen profile."""
    u=user_from_context(); d=dishes.get(dish_id)
    if not d or not allowed(d,u): raise ValueError("Dish unavailable or violates diet/allergen restrictions")
    r=restaurants[d["restaurant_id"]]
    if not r["is_open"]: raise ValueError("Restaurant closed")
    cart=cart_for(u["id"])
    if cart and dishes[cart[0]["dish_id"]]["restaurant_id"]!=d["restaurant_id"]: raise ValueError("One restaurant per cart")
    old=next((x for x in cart if x["dish_id"]==dish_id),None)
    if old: old["quantity"]+=quantity
    else: cart.append({"dish_id":dish_id,"quantity":quantity})
    return view_cart_data(u["id"])

@mcp.tool()
def view_cart():
    """View the authenticated user's cart."""
    return view_cart_data(user_from_context()["id"])

@mcp.tool()
def preview_order():
    """Create a short-lived confirmation id. Always show the preview to the user."""
    import secrets
    from datetime import timedelta
    u=user_from_context(); uid=u["id"]; cart=cart_for(uid)
    if not cart: raise ValueError("Cart is empty")
    total=cart_total(cart)
    if total>2000: raise ValueError("Order exceeds ₹2,000; ask user to approve the higher amount explicitly")
    cid=secrets.token_urlsafe(20)
    confirmations[cid]={"uid":uid,"total":total,"expires":datetime.now(timezone.utc)+timedelta(minutes=5),"used":False}
    return {"confirmation_id":cid,"expires_in_seconds":300,"cart":view_cart_data(uid)}

@mcp.tool()
def place_order(confirmation_id:str):
    """Place only with a valid, unused, unexpired id returned by preview_order."""
    u=user_from_context(); c=confirmations.get(confirmation_id)
    if not c or c["uid"]!=u["id"] or c["used"] or c["expires"]<datetime.now(timezone.utc): raise ValueError("Valid confirmation id required")
    if cart_total(cart_for(u["id"]))!=c["total"]: raise ValueError("Cart changed; preview again")
    c["used"]=True
    import uuid
    oid="TG"+uuid.uuid4().hex[:10].upper()
    orders[oid]={"order_id":oid,"user_id":u["id"],"status":"PLACED","items":cart_for(u["id"]).copy(),"total":c["total"]}
    from main import carts
    carts[u["id"]]=[]
    return orders[oid]

@mcp.tool()
def track_order(order_id:str):
    """Track an order belonging to the authenticated user."""
    u=user_from_context(); o=orders.get(order_id)
    if not o or o["user_id"]!=u["id"]: raise ValueError("Order not found")
    return o

@mcp.tool()
def cancel_order(order_id:str):
    """Cancel an order before preparation starts."""
    u=user_from_context(); o=orders.get(order_id)
    if not o or o["user_id"]!=u["id"]: raise ValueError("Order not found")
    if o["status"] not in ["PLACED","ACCEPTED"]: raise ValueError("Too late to cancel")
    o["status"]="CANCELLED"; return o

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
