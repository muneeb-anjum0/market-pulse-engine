FROM node:22-bookworm-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend ./
COPY services/api/static/fonts /app/services/api/static/fonts
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV HOME=/tmp PYTHONPATH=/app OMP_NUM_THREADS=4 MKL_NUM_THREADS=4
COPY services/api/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY services /app/services
COPY infra /app/infra
COPY --from=frontend /app/services/api/static/dist /app/services/api/static/dist
USER 10001
CMD ["uvicorn", "services.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
