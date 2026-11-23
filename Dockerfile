# Image de l'API de triage : Python, les dépendances du groupe « api » et le fichier de l'API.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.19 /uv /bin/uv

WORKDIR /app

# Les dépendances sont installées avant le code : Docker ne refait cette étape que si elles changent.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --only-group api

COPY deploiement/api.py .

ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8010
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8010"]
