import os
import httpx
from fastapi import FastAPI,Header,Request
from pydantic import BaseModel

import guardrails

app = FastAPI(title="ShopHub Orders Sub-Agent")
STORE_API_URL = os.getenv("STORE_API_URL" , "http://localhost:8001")
SKILLS = {"list_orders","lookup_order","refund_order","cancel_order"}


class JsonRpcRequest(BaseModel):
	jsonrpc:str = "2.0"
	id:str | int | None = None
	method:str 
	params:dict = {}

@app.get("/health")
def health():
	return {"status":"ok"}

@app.get("/.well-known/agent.json")
def agent_card(request: Request):
	base_url = str(request.base_url).rstrip("/")
	return {
	"name":"order_agent",
	"description":"Domain sub-agent that manages store orders, lookups, refunds,and cancellations.",
	"endpoint":base_url,
	"protocol":"json-rpc-2.0",
	"skills": [
	{"name":"list_orders","description":"List orders for the merchant, optionally filtered by status"},
	{"name":"lookup_order","description":"look up one order by ID."},
	{"name":"refund_order","description":"refund an order by ID."},
	{"name":"cancel_order" ,"description":"cancel an order by ID"},
	],
}


def praser_error(resp: httpx.Response)-> dict:
	try:
		detail = resp.json().get("detail",resp.text)
	except Exception:
		detail = resp.text
	return {"ok":False,"status_code":resp.status_code,"error":guardrails.redact_pii(str(detail))}

async def call_store_skill(method:str, params:dict ,auth_header:str)->dict:
	headers = {"Authorization":auth_header}
	async with httpx.AsyncClient(base_url=STORE_API_URL,timeout=10.0) as client:
		if method == "list_orders":
			query = {"status": params["status"]} if params.get("status") else {}
			resp = await client.get("/orders",params = query,headers=headers)
			if resp.status_code >=400:
				return praser_error(resp)
			return{"ok":True , "orders":guardrails.sanitize_orders(resp.json())}

		order_id = str(params.get("id","")).strip()
		if not order_id:
			return {"ok":False , "error":"Missing order id"}

		if method == "lookup_order":
			resp = await client.get("/orders/lookup", params={"id":order_id},headers=headers)
			if resp.status_code >=400:
				return praser_error(resp)
			data =resp.json()

			if not data.get("status"):
				return {"ok":False ,"error":data.get("message","order not found")}
			return {"ok":True ,"order":guardrails.sanitize_order(data["order"])}
		path = "/orders/refund" if method =="refund_order" else "/orders/cancel"
		resp =await client.post(path , json={"id":order_id},headers=headers)
		if resp.status_code >=400:
			return praser_error(resp)
		data = resp.json()
		return {"ok":True ,"action":data.get("status"),"order":guardrails.sanitize_order(data["order"])}

@app.post("/")
async def handle_rpc(rpc:JsonRpcRequest,authorization:str | None =Header(default=None)):
	if not authorization or not authorization.startswith("Bearer "):
		return {"jsonrpc":"2.0", "id":rpc.id,"error":{"code":-32001,"message":"Missing bearer token"}}
	if rpc.method not in SKILLS:
		return {"jsonrpc":"2.0","id":rpc.id,"error":{"code":-32601,"message":f"unknown method:{rpc.method}"}}
	try:
		result = await call_store_skill(rpc.method,rpc.params,authorization)
		return {"jsonrpc":"2.0","id":rpc.id,"result":result}
	except httpx.RequestError as exc:
		return {"jsonrpc":"2.0","id":rpc.id,"error":{"code":-32000,"message":f"store API error:{exc}"}}


