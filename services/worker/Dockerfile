FROM pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime
WORKDIR /app
ENV PYTHONPATH=/app OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false
COPY services/worker/requirements.txt /tmp/requirements.txt
COPY services/worker/requirements-inference.txt /tmp/requirements-inference.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt -r /tmp/requirements-inference.txt \
    && mkdir -p /cache/huggingface && chmod 777 /cache/huggingface
COPY services /app/services
COPY infra /app/infra
USER 10001
CMD ["python", "-m", "services.worker.main"]
