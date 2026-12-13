# Backend image — deployed to Render (docs/05-open-questions.md Q1).
# Docker from day one because Phase 5's PDF renderer (WeasyPrint) needs
# system libraries that a plain Python build can't install.
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Pango (with HarfBuzz) for WeasyPrint's bill PDFs. Fonts are bundled in
# app/bills/fonts, so no font packages are needed.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY alembic.ini .
COPY migrations ./migrations
COPY app ./app

# Never run as root in production.
RUN useradd --create-home appuser
USER appuser

# Render injects PORT; default to 8000 locally.
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]
