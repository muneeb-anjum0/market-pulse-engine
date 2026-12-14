"""Shared CUDA admission lock for enrichment, model loading and synthesis."""
import threading
GPU_LOCK = threading.Lock()
MODELS_READY = threading.Event()
