FROM python:3.12-slim AS build
WORKDIR /app
RUN pip install --no-cache-dir uv==0.9.28
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --python /usr/local/bin/python

FROM python:3.12-slim
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONPATH=/app PYTHONDONTWRITEBYTECODE=1
COPY --from=build /app/.venv .venv
COPY app app
COPY migrations migrations
COPY alembic.ini ./
USER 65534:65534
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
