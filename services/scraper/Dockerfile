FROM python:3.12-slim
WORKDIR /app
ENV PYTHONPATH=/app OMP_NUM_THREADS=4 MKL_NUM_THREADS=4
COPY services/scraper/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY services /app/services
COPY infra /app/infra
USER 10001
CMD ["python", "-m", "services.scraper.main"]
