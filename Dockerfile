#stage 1 : Install dependencies into a clean virtual environment
FROM python:3.11-slim AS builder

WORKDIR /app
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY pyproject.toml ./
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir .


#Stage 2: Minimal runtime image with non-root user
FROM python:3.11-slim

RUN adduser --disabled-password --gecos "" appuser
WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"


COPY store_api.py guardrails.py orders_agent.py llm.py orchestrator.py ./

USER appuser