# ── deps layer ────────────────────────────────────────────────────────────────
FROM python:3.11-slim AS deps
WORKDIR /app
COPY pyproject.toml .
# Install runtime deps only (no dev extras)
RUN mkdir -p app && touch app/__init__.py \
    && pip install --no-cache-dir -e "." \
    && rm -rf app

# ── dev target ────────────────────────────────────────────────────────────────
FROM deps AS dev
RUN pip install --no-cache-dir pytest pytest-asyncio ruff mypy
COPY . .
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

# ── prod target ───────────────────────────────────────────────────────────────
FROM deps AS prod
COPY . .
COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
EXPOSE 8000
ENTRYPOINT ["/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
