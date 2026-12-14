FROM python:3.12-slim
WORKDIR /app
COPY scrapers/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY scrapers /app/scrapers
COPY shared /app/shared
USER 10001
CMD ["python", "-m", "scrapers.ingest"]
