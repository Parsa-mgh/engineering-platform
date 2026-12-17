# syntax=docker/dockerfile:1
FROM python:3.11-slim AS dependencies
WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.11-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TMPDIR=/data/tmp
RUN apt-get update && apt-get install -y --no-install-recommends \
      tesseract-ocr tesseract-ocr-eng libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 app \
    && mkdir -p /app /app/data /data/tmp \
    && chown -R app:app /app /data
COPY --from=dependencies /install /usr/local
WORKDIR /app
COPY --chown=app:app core/ ./core/
COPY --chown=app:app api/ ./api/
COPY --chown=app:app scan2cad.py .
USER app
EXPOSE 8000
CMD ["uvicorn","api.main:app","--host","0.0.0.0","--port","8000"]
