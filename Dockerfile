# Build from the repo root:  docker build -t twiggy .
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/uv

# Same layout as the repo, so the seed script finds data/raw.
WORKDIR /twiggy/backend

# Dependencies first: Docker reuses this layer until they change.
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --frozen --no-dev --no-cache

# Run as an ordinary user, who owns the files whatever their permissions were on the build machine.
RUN useradd --system twiggy
COPY --chown=twiggy backend/ ./
COPY --chown=twiggy data/raw/ /twiggy/data/raw/

ENV PATH="/twiggy/backend/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

USER twiggy

CMD ["./start.sh"]
