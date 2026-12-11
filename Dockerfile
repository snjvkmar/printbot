FROM python:3.12-slim

# WeasyPrint needs pango and harfbuzz; the Andika font is bundled in assets/fonts.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv
COPY . .
# Editable install: the code finds templates/, prompts/ and assets/ relative to the source tree.
RUN pip install --no-cache-dir -e ".[postgres,s3]"

ENV PYTHONUNBUFFERED=1 STORAGE_DIR=/data/pdfs
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
