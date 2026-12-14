FROM python:3.12-slim
WORKDIR /app
ENV HOME=/tmp
RUN pip install --no-cache-dir torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu
COPY api/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && mkdir -p /cache/huggingface && chmod 777 /cache/huggingface
COPY api/inference-requirements.txt /tmp/inference-requirements.txt
RUN pip install --no-cache-dir -r /tmp/inference-requirements.txt
COPY api /app/api
COPY shared /app/shared
USER 10001
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
