# Built from the workspace root (context = "../.."), so the image can install
# this service together with libs/shop-core as one uv workspace.
FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app

# The workspace definition (and the lock file, if you committed one).
COPY pyproject.toml uv.lock* ./
COPY libs/shop-core ./libs/shop-core
COPY services/worker ./services/worker
RUN uv sync --package shop-worker --no-dev --no-editable

ENV PATH="/app/.venv/bin:$PATH"
CMD ["shop-worker"]
