import json
import re
import uuid
import os
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration,ChatResult
from pydantic import BaseModel

ORDER_IE_RE = re.compile(r"\b(\d{4,})\b")
STATUSES = ("PLACED","PAID","SHIPPED","DELIVERED","CANCELLED","REFUNDED") 

def last_human_text(messages: List[BaseMessage])->str:
	for msg in reversed(messages):
		if isinstance(msg,HumanMessage):
			return str(msg.content)
	return ""

def summarize_tool(user_text:str,raw_json:str)->str:
	data = json.loads(raw_json)
	if not data.get("ok"):
		return f"I could not complete the request :{data.get('error','unknown error')}"

	if "order" in data:
		o=data["order"]
		return f"Order{o['id']} ({o['customer_name']}) is {o['status']}, total{o['total']} Note:{o['customer_note']}"

	orders = data.get("orders",[])
	if not orders:
		return "No matching orders were found for your store."

	lower = user_text.lower()
	by_customer =[O for o in orders if any(p in lower for p in o['customer_name'].lower().split())]
	if by_customer:
		latest = sorted(by_customer,key=lambda o:o["placed_at"])[-1]
		return f"latest order for {latest['customer_name']} is {latest['id']} ({latest['status']},total{latest['total']})"
	lines = [f"-{o['id']} :{o['customer_name']} ({o['status']}, {o['total']},{o['placed_at']})" for o in orders]
	return "Matching orders:\n" + "\n".join(lines)


class FakeChatModel(BaseModel):
	@property
	def _llm_type(self)->str:
		return "fake-shophub"

	def bind_tools(self, tools,**kwargs):
		return self

	def _generate(self,messages: list[BaseMessage], stop=None, run_manager=None, **kwargs)-> ChatResult:
		user_text = last_human_text(messages)
		last = messages[-1]

		if isinsatnce(last,ToolMessage):
			reply = summarize_tool(user_text,str(last.content))
			return ChatResult(generations=[ChatGeneration(messages=AIMessage(content=reply))])
		lower = user_text.lower()
		match = ORDER_ID_RE.search(user_text)
		order_id = match.group(1) if match else None
		call_id = f"call_(uuid.uuid4().hex[:8])"

		if "refund" in lower and order_id:
			msg = AIMessage(content="",tool_calls=[{"id":call_id,"name":"refund_order","args":{"id":order_id}}])
		elif "cancel" in lower and order_id:
			msg = AIMessage(content="", tool_calls=[{"id":call_id,:"name":"cancel_order","args": {"id":order_id}}])
		elif order_id:
			msg = AIMessage(content="", tool_calls=[{"id":call_id,:"name":"lookup_order","args": {"id":order_id}}])
		elif any(s.lower() in lower for s in STATUSES):
			status = next(s for s in STATUSES if s.lower() in lower)
			msg = AIMessage(content="", tool_calls=[{"id":call_id,:"name":"list_orders","args": {"status":status}}])
		elif "order" in lower or "customer" in lower:
			msg = AIMessage(content="", tool_calls=[{"id":call_id,:"name":"list_orders","args": {}}])
		else:
			msg = AIMessage(contents = "I can check orders, lookup an order by ID, or prepare a refund/cancel proposal")

		return ChatResult(generations=[ChatGeneration(messages=msg)])

def get_llm()->BaseChatModel:
	provider = os.getenv("LLM_PROVIDER","fake").strip().lower()
	if provider =="ollama":
		from lanchain_ollama import ChatOllama

		return ChatOllama(
		model = os.getenv("OLLAMA_MODEL",'llama3.1'),
		base_url=os.getenv("OLLAMA_BASE_URL","http://localhost:11434"),
		temparature=0
		)

	return FakeChatModel()




