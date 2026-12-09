# Built from the workspace root (context = "../.."), so the image can install
# this service together with libs/acme-money from the same uv workspace.
FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app

COPY pyproject.toml uv.lock* ./
COPY libs/acme-money ./libs/acme-money
COPY services/notifier ./services/notifier
RUN uv sync --package acme-notifier --no-dev --no-editable

ENV PATH="/app/.venv/bin:$PATH"
CMD ["acme-notifier"]
