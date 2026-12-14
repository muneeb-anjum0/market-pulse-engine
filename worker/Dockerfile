FROM pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime
WORKDIR /app
COPY worker/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && mkdir -p /cache/huggingface && chmod 777 /cache/huggingface
COPY worker /app/worker
COPY shared /app/shared
USER 10001
CMD ["python", "-m", "worker.enrich"]
