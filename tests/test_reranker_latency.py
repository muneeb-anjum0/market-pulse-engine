"""Opt-in benchmark against the actual warm service, never mocked model speed."""
import os
import statistics
import time
import httpx
import pytest


@pytest.mark.skipif(os.getenv('RUN_LIVE_RERANK_BENCHMARK')!='1',reason='Requires running GPU services')
def test_uncached_gpu_reranking_latency():
    base=os.getenv('LIVE_API_URL','http://127.0.0.1:8000')
    measurements=[];fallbacks=[]
    with httpx.Client(timeout=30) as client:
        for index in range(20):
            topic=('Pakistan diplomacy','Gaza regional reporting','AI infrastructure investment',
                   'International sports','NVIDIA GPU inference','World politics','Open source models')[index%7]
            response=client.get(base+'/search',params={'q':topic+' benchmark '+str(time.time_ns())})
            response.raise_for_status()
            timing=response.json()['timings']
            assert timing['rerank_cached'] is False
            assert timing['candidate_count']==12
            if timing['rerank_backend']!='gpu':
                fallbacks.append(timing);continue
            measurements.append(timing['rerank_ms'])
            if len(measurements)==7:break
    assert len(measurements)==7,{'gpu':measurements,'fallbacks':fallbacks}
    print('Actual uncached reranking milliseconds:',measurements)
    assert statistics.median(measurements)<150,measurements
