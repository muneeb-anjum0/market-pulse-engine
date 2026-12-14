"""Private GPU reranking serialized with all other CUDA inference."""
import os
import logging
import threading
import time
import torch
from worker.runtime import GPU_LOCK, MODELS_READY

MODEL=None
LOAD=threading.Lock()

def prepare():
    global MODEL
    from sentence_transformers import CrossEncoder
    if MODEL is not None or not MODELS_READY.is_set() or not LOAD.acquire(False):
        return
    try:
        with GPU_LOCK:
            if MODEL is not None:return
            from worker.telemetry import snapshot
            torch.cuda.empty_cache()
            if snapshot()['vram_used_mb']+800>5.2*1024:return
            encoder=CrossEncoder(os.getenv('RERANKER_MODEL','BAAI/bge-reranker-base'),
                device='cuda:0',max_length=80,cache_dir='/cache/reranker/hub',local_files_only=True,
                automodel_args={'torch_dtype':torch.float16},
                default_activation_function=torch.nn.Identity())
            encoder.model.eval()
            with torch.inference_mode():
                encoder.predict([("Startup relevance check","Retrieved article evidence. "*30)]*12,
                    batch_size=12,show_progress_bar=False)
            MODEL=encoder
            torch.cuda.empty_cache()
    except Exception as exc:
        logging.warning('GPU reranker unavailable: %s',type(exc).__name__)
    finally:
        LOAD.release()

def score(query,passages):
    if MODEL is None or not GPU_LOCK.acquire(False):
        return None
    try:
        from worker.telemetry import snapshot
        if snapshot()['vram_used_mb']+500>5.2*1024:
            torch.cuda.empty_cache()
            if snapshot()['vram_used_mb']+500>5.2*1024:return None
        start=time.perf_counter()
        with torch.inference_mode():
            values=MODEL.predict([(query,p) for p in passages],batch_size=12,
                show_progress_bar=False,convert_to_numpy=True)
        return {'scores':[float(x) for x in values],'inference_ms':round((time.perf_counter()-start)*1000,2)}
    finally:
        GPU_LOCK.release()
