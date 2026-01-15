# ---- Builder: compile wheels (gcc/g++ needed for python-Levenshtein etc.) ----
FROM python:3.12-slim AS builder

RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc g++ \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build
COPY requirements.txt .
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r requirements.txt

# ---- Runtime ----
FROM python:3.12-slim

WORKDIR /app

COPY --from=builder /wheels /wheels
COPY requirements.txt .
RUN pip install --no-cache-dir --no-index --find-links=/wheels -r requirements.txt \
    && rm -rf /wheels

COPY . .

# faiss_db: FAISS writes CWD-relative paths until Phase 5 removes it.
# /data/uploads: chown before first mount so the named volume inherits ownership.
RUN useradd -m appuser \
    && mkdir -p /app/faiss_db /data/uploads \
    && chown -R appuser:appuser /app/faiss_db /data/uploads

USER appuser

EXPOSE 8008

# /bin/sh invocation sidesteps the exec-bit not surviving Windows checkouts
ENTRYPOINT ["/bin/sh", "/app/docker-entrypoint.sh"]
