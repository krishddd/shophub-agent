 
 						Shophub Order support agent:
 This is multi-tenant order support assistant built with python 3.11 ,FastAPI and LangGraph store staff login with a merchant token to look up by status , and request refunds or cancellations that require human approval before anything changes.


 What Each file Does:
 .Store_api.py :(port 8001)- Mock store backend with Merchants a, Merchants b and 12 sample orders.
 .guardrails.py - Masks customer emails / phone numbers and strip prompt injection text from customer note.
 .order_agent.py (Port 8002)- Sub-agent that talks to the storeapi, applies guardrails and exposes a json-rpc.2.0 endpoint plus and agent card at ./well-known-agent.json.
 .llm.py-Picks the LLM based model on LLM_provider.Defaults to offline Fake LLMchat model or connects to local ollama(OLLAMA).
.orchestrator.py(port 8000)- Main FastAPI + LangGraph server handles login checks SSE chat streaming and pausing for the approvalon Refund/Cancellations



Step1 : Install Dependencies
Run these commands from the project folder:
