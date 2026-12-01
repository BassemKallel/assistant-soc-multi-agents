FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv

# Le code est sous /app/backend : la configuration cherche ses fichiers relativement à backend/.
WORKDIR /app/backend
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 PATH="/app/backend/.venv/bin:$PATH"

COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project

COPY app ./app
COPY config ./config

# Utilisateur sans droits ; data/ reçoit la base SQLite (à monter en volume).
RUN useradd --system --no-create-home soc && mkdir data && chown soc data
USER soc

EXPOSE 8000
# 0.0.0.0 : dans le conteneur, sinon le port publié serait injoignable. Compose le publie sur 127.0.0.1 seulement.
CMD ["python", "-m", "uvicorn", "app.api.main:creer", "--factory", "--host", "0.0.0.0", "--port", "8000"]
