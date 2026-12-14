"""Short-lived single-use synthesis tickets and a private-worker SSE proxy."""
import json
import os
import secrets
import threading
import time
import httpx

TICKETS = {}
LOCK = threading.Lock()


def admission(text,articles):
    base=os.getenv('WORKER_URL','http://gpu-worker:8001')
    try:
        with httpx.Client(timeout=3) as client:
            state=client.get(base+'/status').raise_for_status().json()
            if not state.get('loaded'):
                client.post(base+'/prepare',headers={'x-worker-token':os.environ['SYNTHESIS_TOKEN']}).raise_for_status()
                return None,'Local Qwen is '+state.get('state','loading')+'. Showing Instant Brief while the model prepares.'
            if state.get('busy') or not state.get('batch_ready'):
                return None,'The GPU is busy with an enrichment or synthesis job. Showing Instant Brief.'
    except Exception:
        return None,'Local synthesis is unavailable. Showing Instant Brief.'
    with LOCK:
        now=time.time()
        for key in list(TICKETS):
            if TICKETS[key]['expires']<now:del TICKETS[key]
        if len(TICKETS)>=16:
            return None,'The synthesis queue is full. Showing Instant Brief.'
        token=secrets.token_urlsafe(32)
        TICKETS[token]={'query':text,'articles':[{key:row[key] for key in ('id','title','summary','url')} for row in articles[:6]],'expires':now+90}
    return '/synthesize?ticket='+token,None


def consume(token):
    with LOCK:
        item=TICKETS.pop(token,None)
    return item if item and item['expires']>=time.time() else None


async def proxy(item):
    def fallback(note):
        return 'data: '+json.dumps({'event':'fallback','note':note})+'\n\n'
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(240,connect=5)) as client:
            async with client.stream('POST',os.getenv('WORKER_URL','http://gpu-worker:8001')+'/synthesize',
                headers={'x-worker-token':os.environ['SYNTHESIS_TOKEN']},
                json={key:item[key] for key in ('query','articles')}) as response:
                if response.status_code!=200:
                    yield fallback('GPU admission changed or VRAM is tight. Showing Instant Brief.');return
                async for line in response.aiter_lines():
                    yield line+'\n'
    except Exception:
        yield fallback('Local synthesis was interrupted. Showing Instant Brief.')
