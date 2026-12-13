# ShopHub Order Support Agent

This is a multi-tenant order support assistant built with **Python 3.11**, **FastAPI**, and **LangGraph**. Store staff log in with a merchant token to look up orders by ID or status, and request refunds or cancellations that require human approval before anything changes.

---

## What Each File Does

- `store_api.py` *(port `8001`)* — Mock store backend with `merchant_a`, `merchant_b`, and 12 sample orders.
- `guardrails.py` — Masks customer emails/phone numbers and strips prompt-injection text from `customer_note`.
- `orders_agent.py` *(port `8002`)* — Sub-agent that talks to the Store API, applies guardrails, and exposes a JSON-RPC 2.0 endpoint plus an Agent Card at `/.well-known/agent.json`.
- `llm.py` — Picks the LLM based on `LLM_PROVIDER`. Defaults to an offline `FakeChatModel` (`fake`) or connects to local Ollama (`ollama`).
- `orchestrator.py` *(port `8000`)* — Main FastAPI + LangGraph server. Handles login checks, SSE chat streaming, and pausing for approval on refunds and cancellations.

---

## Step 1: Install Dependencies

Run these commands from the project folder:

```cmd
python -m venv .venv
.venv\Scripts\activate.bat
pip install -e ".[dev]"
```

---

## Step 2: Start the Three Services

Open **3 separate terminals** in the project folder and run one command in each.

**Terminal 1 — Store API (`8001`):**
```cmd
uvicorn store_api:app --port 8001
```

**Terminal 2 — Orders Sub-Agent (`8002`):**
```cmd
uvicorn orders_agent:app --port 8002
```

**Terminal 3 — Orchestrator (`8000`):**

*Offline Fake-LLM mode (no API keys or LLM server needed):*
```cmd
set DATABASE_URL=
set LLM_PROVIDER=fake
uvicorn orchestrator:app --port 8000
```

*Or using local Ollama instead:*
```cmd
set DATABASE_URL=
set LLM_PROVIDER=ollama
uvicorn orchestrator:app --port 8000
```

---

## Step 3: Test the System

### Demo Tokens

| Token | Role / Access |
| :--- | :--- |
| `token_merchant_a` | Staff for `merchant_a` (orders `1101`–`1106`) |
| `token_merchant_b` | Staff for `merchant_b` (orders `1107`–`1112`) |
| `token_no_merchant` | Valid login with no store assigned (blocked with HTTP `403`) |

---

### Option A: Using FastAPI Swagger UI (Browser)

Each service has a built-in interactive docs page where you can test every endpoint without `curl`:

- **Orchestrator:** `http://localhost:8000/docs`
- **Orders Sub-Agent:** `http://localhost:8002/docs`
- **Store API:** `http://localhost:8001/docs`

**How to run the 5 checks in Swagger UI:**

1. **Sub-agent card:** Open `http://localhost:8002/docs`, expand `GET /.well-known/agent.json`, click **Try it out** -> **Execute**.
2. **Fail-closed auth (`403`):** Open `http://localhost:8000/docs`, expand `POST /chat/stream`, click **Try it out**. Set `authorization` to `Bearer token_no_merchant`, body to `{"thread_id": "t0", "message": "list orders"}`, and click **Execute**.
3. **Tenant isolation:** In `POST /chat/stream`, set `authorization` to `Bearer token_merchant_a` and body to `{"thread_id": "t1", "message": "lookup order 1107"}`. The response returns `order not found`.
4. **Request a refund:** In `POST /chat/stream`, use `Bearer token_merchant_a` and body `{"thread_id": "t5", "message": "refund order 1102"}`. The response shows a `proposal` event and pauses.
5. **Approve the refund:** Expand `POST /chat/decision`, set `authorization` to `Bearer token_merchant_a`, body to `{"thread_id": "t5", "decision": "approve"}`, and click **Execute**.

> **Note:** Swagger UI waits for the stream to finish before showing the full SSE text, whereas `curl -N` prints events live.

---

### Option B: Using `curl` (Terminal)

**1. Check the sub-agent card:**
```cmd
curl.exe http://localhost:8002/.well-known/agent.json
```

**2. Check fail-closed auth (should return `403`):**
```cmd
curl.exe -i -X POST http://localhost:8000/chat/stream ^
  -H "Authorization: Bearer token_no_merchant" ^
  -H "Content-Type: application/json" ^
  -d "{\"thread_id\":\"t0\",\"message\":\"list orders\"}"
```

**3. Check tenant isolation (`merchant_a` asking for `merchant_b`'s order `1107` -> `order not found`):**
```cmd
curl.exe -N -X POST http://localhost:8000/chat/stream ^
  -H "Authorization: Bearer token_merchant_a" ^
  -H "Content-Type: application/json" ^
  -d "{\"thread_id\":\"t1\",\"message\":\"lookup order 1107\"}"
```

**4. Request a refund (pauses and returns a `proposal` event):**
```cmd
curl.exe -N -X POST http://localhost:8000/chat/stream ^
  -H "Authorization: Bearer token_merchant_a" ^
  -H "Content-Type: application/json" ^
  -d "{\"thread_id\":\"t5\",\"message\":\"refund order 1102\"}"
```

**5. Approve the refund (resumes and completes the refund):**
```cmd
curl.exe -X POST http://localhost:8000/chat/decision ^
  -H "Authorization: Bearer token_merchant_a" ^
  -H "Content-Type: application/json" ^
  -d "{\"thread_id\":\"t5\",\"decision\":\"approve\"}"
```

_

## Step 4: Run Automated Tests (`pytest`)

Runs completely offline with no API key or running servers needed (`LLM_PROVIDER=fake`, using `respx` + `ASGITransport`):

```cmd
.venv\Scripts\python.exe -m pytest -v
```

This runs 5 tests in `tests/test_app.py` verifying fail-closed `403` auth, cross-tenant isolation (`1107` hidden from `merchant_a`), PII/injection guardrails, and refund/cancel proposal approval and rejection.
