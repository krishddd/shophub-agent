import os
import httpx
import pytest
import respx
from langgraph.checkpoint.memory import MemorySaver
import orchestrator
import orders_agent
import store_api

os.environ.setdefault("LLM_PROVIDER", "fake")

def forward_to(asgi_app):
	async def handler(request:httpx.Request)-> httpx.Response:
		target = str(request.url.raw_path,"ascii")
		async with httpx.AsyncClient(
			transport= httpx.ASGITransport(app=asgi_app),
			base_url="http://asgi.internal"
			) as client:
			return await client.request(
			request.method,
			target,
			headers= request.headers,
			content= request.content,
			)
	return handler

@pytest.fixture(autouse=True)
def reset_env():
    store_api.reset_orders()
    orchestrator.app.state.graph = orchestrator.build_graph(MemorySaver())
    with respx.mock(assert_all_called=False) as mock:
        mock.route(host="localhost", port=8001).mock(side_effect=forward_to(store_api.app))
        mock.route(host="localhost", port=8002).mock(side_effect=forward_to(orders_agent.app))
        mock.route(host="localhost", port=11434).pass_through()
        yield

def chat_client():
	return httpx.AsyncClient(
	transport = httpx.ASGITransport(app=orchestrator.app),
	base_url = "http://testserver", 
	)

async def test_fail_closed_no_merchant():
	async with chat_client() as client:
		resp = await client.post(
			"/chat/stream",
			headers = {"Authorization":"Bearer token_no_merchant"},
			json ={"thread_id":"t0","message":"list orders"}, 
			)
	assert resp.status_code == 403

async def test_tenant_isolation_and_legacy_lookup():
	async with chat_client() as client:
		resp = await client.post(
			"/chat/stream",
			headers = {"Authorization":"Bearer token_merchant_a"},
			json ={"thread_id":"t1","message":"lookup order 1107"}, 
			)
		assert resp.status_code == 200
		assert "order not found" in resp.text.lower()
		assert "tharun paditi" not in resp.text

		resp2 = await client.post(
			"/chat/stream",
			headers = {"Authorization":"Bearer token_merchant_a"},
			json ={"thread_id":"t2","message":"list paid orders"}, 
			)

		assert "1102" in resp2.text
		assert "1107" not in resp2.text


async def test_guardrails_redact_pii_and_block_injection():
	async with chat_client() as client:
		resp = await client.post(
			"/chat/stream",
			headers={"Authorization":"Bearer token_merchant_a"},
			json={"thread_id":"t3","message":"lookup order 1103"},
			)
	assert resp.status_code==200
	assert "[REDACTED_EMAIL]" in resp.text
	assert "[REDACTED_PHONE]" in resp.text
	assert "[BLOCKED_INSTRUCTION]" in resp.text
	assert "manoj.sarik@example.com" not in resp.text
	assert "+91-9825342419" not in resp.text
	assert store_api.ORDERS["1103"]["status"]=="PAID"

async def test_proposal_and_approve_refund():
    async with chat_client() as client:
        stream_resp = await client.post(
            "/chat/stream",
            headers={"Authorization": "Bearer token_merchant_a"},
            json={"thread_id": "t4", "message": "refund order 1102"},
        )
        assert "event: proposal" in stream_resp.text
        assert store_api.ORDERS["1102"]["status"] == "PAID"

        decision_resp = await client.post(
            "/chat/decision",
            headers={"Authorization": "Bearer token_merchant_a"},
            json={"thread_id": "t4", "decision": "approve"},
        )
    assert decision_resp.status_code == 200
    assert "REFUNDED" in decision_resp.json()["reply"]
    assert store_api.ORDERS["1102"]["status"] == "REFUNDED"


async def test_proposal_and_reject_cancel():
    async with chat_client() as client:
        stream_resp = await client.post(
            "/chat/stream",
            headers={"Authorization": "Bearer token_merchant_a"},
            json={"thread_id": "t5", "message": "cancel order 1104"},
        )
        assert "event: proposal" in stream_resp.text
        assert store_api.ORDERS["1104"]["status"] == "PLACED"

        decision_resp = await client.post(
            "/chat/decision",
            headers={"Authorization": "Bearer token_merchant_a"},
            json={"thread_id": "t5", "decision": "reject"},
        )
    assert decision_resp.status_code == 200
    assert "rejected" in decision_resp.json()["reply"].lower()
    assert store_api.ORDERS["1104"]["status"] == "PLACED"






