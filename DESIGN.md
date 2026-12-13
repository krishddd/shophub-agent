# ShopHub Order Support — Design Document

## 1. Architecture

The app is split into three separate HTTP services so the chat orchestrator never imports store logic or order tools directly:

```text
+-------------+   HTTP + SSE + Bearer Token    +----------------------+
|   Client    | -----------------------------> |  Orchestrator (:8000)|
|   (curl)    | <----------------------------- |  LangGraph + HITL    |
+-------------+   SSE events / /chat/decision  +----------+-----------+
                                                          |
                          1. GET /.well-known/agent.json  |
                          2. POST / (JSON-RPC 2.0)        |
                             + forwarded Bearer Token     v
+-------------+   REST + forwarded Bearer      +----------------------+
|  Store API  | <----------------------------- | Orders Agent (:8002) |
|   (:8001)   | -----------------------------> | Tools + Guardrails   |
+-------------+   Orders JSON / 200+status:false +--------------------+
```

## 2. How One Chat Turn Works

1. **Login check (`verify_caller`):** When a request hits `POST /chat/stream`, the orchestrator calls `GET /auth/me` on the Store API. If the token has no merchant, it immediately returns HTTP `403` before touching the LLM.
2. **Thread isolation & token safety:** LangGraph threads are prefixed with the merchant ID (`merchant_a:t1`). The bearer token is passed via `config["configurable"]` instead of `AgentState` so it is never saved into checkpoints.
3. **LLM + tool routing:** `agent_node` calls the LLM with the 4 order tools bound. If the model asks to run a tool, the server streams a `tool_started` event and moves to `tools_node`.
4. **Sub-agent & guardrails:** `tools_node` reads `/.well-known/agent.json` to find the sub-agent endpoint, then sends a JSON-RPC 2.0 request with the caller's token. `orders_agent.py` calls the Store API, handles the legacy HTTP `200` + `"status": false` lookup response, masks emails/phones, and replaces prompt-injection text in `customer_note` with `[BLOCKED_INSTRUCTION]`.
5. **Human approval (`interrupt`):** For `refund_order` and `cancel_order`, `tools_node` first confirms the order exists, then calls LangGraph's `interrupt(proposal)` to pause and stream a `proposal` event. Sending `"approve"` to `POST /chat/decision` runs the action; `"reject"` cancels it.

## 3. Key Trade-Offs

- **Simple JSON-RPC 2.0 over `a2a-sdk`:** Writing ~15 lines of FastAPI JSON-RPC code kept the sub-agent easy to read and debug, though it only implements the small part of A2A we need.
- **Regex guardrails over a classifier model:** Regex rules in `guardrails.py` add zero latency and catch emails, phone numbers, and common injection phrases (`Assistant:`, `System:`, `ignore previous instructions`), though clever rewordings could get past them.
- **Flat file layout:** Keeping all 5 Python files in the root folder avoided unnecessary package boilerplate for a small project.
- **In-memory fallback for checkpoints:** `orchestrator.py` uses `AsyncPostgresSaver` when `DATABASE_URL` starts with `postgres`, and falls back to `MemorySaver` when unset so local runs work without Docker or Postgres.

## 4. Rough Cost & Latency per Turn

- **Fake mode (`LLM_PROVIDER=fake`):** $0, ~15–40 ms per turn (local HTTP calls only).
- **Local Ollama (`llama3.1`):** $0 API cost, ~1–4 seconds per turn depending on hardware (2 model passes when a tool is used).
- **Small hosted model (~800 input + 150 output tokens):** ~$0.0002–$0.001 per turn, ~1–2 seconds latency.

## 5. What Was Cut (and Why)

With a 2-day limit, I focused on getting the core multi-tenant flow, guardrails, human approval, and SSE streaming working end-to-end:

- **Automated `pytest` suite (`R8`):** Replaced with manual `curl` checks against the live services. With more time, I would use `FastAPI TestClient` + `respx` to test tenant isolation, `403` fail-closed auth, and approve/reject flows.
- **Eval harness (`R9`):** Cut the 5-conversation runner script that replays scripted turns in fake mode and prints pass/fail.
- **Docker Compose & live Postgres (`R10` / `R7`):** `AsyncPostgresSaver` is already wired into `orchestrator.py`, but `Dockerfile` and `docker-compose.yml` were cut, so local runs used `MemorySaver`.
