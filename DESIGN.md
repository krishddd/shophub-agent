# ShopHub Order Support — Design Document

## 1. Architecture

The app is split into three separate HTTP services plus PostgreSQL so the chat orchestrator never imports store logic or order tools directly:

```text
+-------------+   HTTP + SSE + Bearer Token    +----------------------+
|   Client    | -----------------------------> |  Orchestrator (:8000)| <--> [PostgreSQL (:5432)]
| (curl/docs) | <----------------------------- |  LangGraph + HITL    |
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
2. **Thread isolation & token safety:** LangGraph threads are prefixed with the merchant ID (`merchant_a:t1`). The bearer token is passed via `config["configurable"]` instead of `AgentState` so it is never saved into PostgreSQL checkpoints.
3. **LLM + tool routing:** `agent_node` calls `get_llm().bind_tools(Tools)`. If the model requests a tool, the server streams a `tool_started` event and moves to `tools_node`.
4. **Sub-agent & guardrails:** `tools_node` reads `/.well-known/agent.json` to discover the sub-agent endpoint, then sends a JSON-RPC 2.0 request with the caller's token. `orders_agent.py` calls the Store API, catches the legacy HTTP `200` + `"status": false` lookup failure, masks emails/phones (`[REDACTED_EMAIL]`, `[REDACTED_PHONE]`), and neutralizes prompt-injection text in `customer_note` with `[BLOCKED_INSTRUCTION]`.
5. **Human approval (`interrupt`):** For `refund_order` and `cancel_order`, `tools_node` first confirms the order exists, then calls LangGraph's `interrupt(proposal)` to pause and stream a `proposal` event. Sending `"approve"` to `POST /chat/decision` executes the action; `"reject"` cancels it.

## 3. Key Trade-Offs

- **Simple JSON-RPC 2.0 over `a2a-sdk`:** Hand-rolling ~15 lines of FastAPI JSON-RPC code kept the sub-agent transparent and easy to debug, though it implements only the subset of A2A needed here.
- **Regex guardrails over a classifier model:** Regex rules in `guardrails.py` add zero latency and catch emails, phone numbers, and common injection phrases (`Assistant:`, `System:`, `ignore previous instructions`), though clever rewordings could bypass static patterns.
- **Flat file layout:** Keeping all Python modules in the root folder avoided unnecessary package boilerplate for a small service set.
- **Database checkpointer with fallback:** `orchestrator.py` uses `AsyncPostgresSaver` when `DATABASE_URL` starts with `postgres` (as configured in `docker-compose.yml`), and falls back to `MemorySaver` when unset for quick local runs and offline `pytest`.

## 4. Rough Cost & Latency per Turn

- **Fake mode (`LLM_PROVIDER=fake`):** $0, ~15–40 ms per turn (local HTTP calls only).
- **Local Ollama (`llama3.1`):** $0 API cost, ~1–4 seconds per turn depending on hardware (two model passes on tool-using turns).
- **Small hosted model (~800 input + 150 output tokens):** ~$0.0002–$0.001 per turn, ~1–2 seconds latency.

## 5. What Was Cut (and Why)

With a 2-day limit, I focused on completing the multi-tenant core, guardrails, HITL approval, `pytest` suite (`tests/test_app.py`), and Docker Compose packaging (`Dockerfile`, `docker-compose.yml`):

- **Mini evaluation harness (`R9`):** Cut the standalone 5-conversation runner script with per-case pass/fail output; covered those 5 core scenarios via `pytest` (`tests/test_app.py`) instead. An eval script would loop over 5 scripted turn lists against `FakeChatModel` (and optionally Ollama) and print per-case `PASS`/`FAIL`.
- **Stretch goals (`S1`–`S4`):** Deferred Terraform/ECS (`S1`), token rate limiting (`S2`), correlation IDs (`S3`), and model routing (`S4`) until core requirements were stable.
- **Note on Docker verification:** `Dockerfile` and `docker-compose.yml` are configured with `postgres:16-alpine` and service healthchecks, though Docker Desktop was not started locally during the final run to test `docker compose up --build` end-to-end.

## 6. What I Would Do With Another Week

1. Add the 5-case scripted evaluation harness (`evals/run_evals.py`) supporting both `fake` and `ollama` modes.
2. Start Docker Desktop to run `docker compose up --build` and verify `AsyncPostgresSaver` restart survival (`docker compose restart orchestrator`) in a clean clone.
3. Add a request correlation ID generated at `/chat/stream` and forwarded through JSON-RPC headers to `orders_agent.py` and `store_api.py` for end-to-end tracing.

## 7. AI Assistant Disclosure

I used an AI coding assistant during development for structure guidance, syntax/bug checks, and documentation drafting, and verified every module through live multi-terminal testing and `pytest`.