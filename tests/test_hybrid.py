from api.retrieval import fuse, retrieve
from api import retrieval
from api.briefing import frame_contrast
from api.storylines import cluster
from worker.grounding import validate_line


def test_rrf_rewards_overlap_and_preserves_rank():
    result=fuse([{'id':1},{'id':2}],[{'id':2,'lexical_score':3},{'id':3}])
    assert result[0]['id']==2
    assert result[0]['rrf_score']==1/62+1/61
    assert result[0]['vector_rank']==2 and result[0]['lexical_rank']==1


def test_reranker_reorders_fused_candidates(monkeypatch):
    rows=[{'id':i,'title':str(i),'body':'Source report','entities':[],'rrf_score':1/(61+i)} for i in range(3)]
    monkeypatch.setattr(retrieval,'candidates',lambda *args:rows)
    class Scores:
        def __call__(self,*args):return ((1,5,2),False)
        def cache_info(self):return type('Cache',(),{'hits':0})()
    monkeypatch.setattr(retrieval,'scores',Scores())
    result,timing=retrieve(None,lambda text:[0.0]*768,'query',limit=2)
    assert [row['id'] for row in result]==[1,2]
    assert timing['candidate_count']==3


def test_contrast_requires_cross_source_divergence():
    rows=[{'id':1,'source':'dawn','sentiment_label':'negative'}, {'id':2,'source':'npr_world','sentiment_label':'neutral'}]
    assert frame_contrast(rows)['title']=='Media Framing Contrast'
    rows[1]['source']='dawn'
    assert frame_contrast(rows) is None


def test_citation_resolution_accepts_paraphrase_and_outlet_names():
    rows=[{'id':5,'source_name':'BBC World','aliases':['BBC'],'title':'Company opens 3 research centers','summary':'New research facilities.','url':'https://example.com/story'}]
    for text in ('New research facilities [S1]', 'BBC World describes a research expansion.', 'Research facilities (BBC World)', 'Research expands [Company opens research centers]'):
        result=validate_line(text,rows)
        assert result['citations'][0]['article_id']==5
        assert '[BBC World](https://example.com/story)' in result['markdown']
    assert validate_line('Facilities [S99]',rows) is None
    assert validate_line('Facilities [S0]',rows) is None


def test_generated_urls_are_replaced_with_verified_database_urls():
    rows=[{'id':1,'source_name':'Dawn','title':'News','url':'https://dawn.com/real'}]
    result=validate_line('[Dawn](https://invented.example/story) reports developments.',rows)
    assert 'invented.example' not in result['markdown']
    assert result['citations'][0]['url']=='https://dawn.com/real'


def test_framing_ring_exact_proportions_and_outlet_counts():
    rows=[{'id':i,'source':source,'sentiment_label':label} for i,(source,label) in enumerate([
        ('dawn','negative'),('dawn','negative'),('npr_world','neutral'),('bbc_world','positive')])]
    result=frame_contrast(rows)
    assert [r['count'] for r in result['ring']]==[1,1,2]
    assert sum(r['percentage'] for r in result['ring'])==100
    assert result['dominant_percent']==50
    assert result['total']==4
    assert next(o for o in result['outlets'] if o['source']=='dawn')['counts']['negative']==2


def test_prompt_includes_every_retrieved_passage_and_comparison_instruction():
    from worker.prompting import messages
    rows=[{'id':i,'source_name':f'Outlet {i}','source':f'outlet_{i}','title':f'Story {i}','url':f'https://example.com/{i}','summary':'Evidence','region':'Pakistan','sentiment_label':'neutral'} for i in range(8)]
    prompt=messages('Compare reporting',rows)
    assert 'not an outlet-by-outlet comparison' in prompt[0]['content']
    assert 'CONSENSUS EVIDENCE' in prompt[1]['content']
    assert '[S8] Source: Outlet 7' in prompt[1]['content']
    assert all(row['url'] in prompt[1]['content'] for row in rows)


def test_neural_pair_cache_reports_real_hits(monkeypatch):
    import httpx
    class BusyClient:
        def post(self,*args,**kwargs):raise httpx.ConnectError('Worker busy')
    monkeypatch.setattr(retrieval,'worker_client',lambda:BusyClient())
    from collections import OrderedDict
    monkeypatch.setattr(retrieval,'SCORE_CACHE',OrderedDict())
    class Model:
        calls=0
        def predict(self,pairs,**kwargs):
            self.calls+=1
            return [1.25 for pair in pairs]
    model=Model()
    monkeypatch.setattr(retrieval,'reranker',lambda:model)
    pairs=((1,'Source text'),)
    assert retrieval.scores('query',pairs)==((1.25,),False)
    assert retrieval.scores('query',pairs)==((1.25,),True)
    assert model.calls==1

def test_story_radar_suppresses_duplicate_headline_prompts():
    from datetime import datetime,timezone
    now=datetime.now(timezone.utc)
    def edge(a,b):
        return {'id':a,'title':'Same developing story','source':'dawn','event_at':now,'sentiment_label':'neutral',
                'peer_id':b,'peer_title':'Same developing story','peer_source':'npr_world','peer_event_at':now,'peer_sentiment_label':'neutral','similarity':.9}
    result=cluster([edge(1,2),edge(3,4)])
    assert len(result)==1


def test_gpu_scores_are_used_and_pair_cache_avoids_duplicate_requests(monkeypatch):
    from collections import OrderedDict
    monkeypatch.setattr(retrieval,'SCORE_CACHE',OrderedDict())
    class Response:
        def raise_for_status(self):return self
        def json(self):return {'scores':[2.5],'inference_ms':37.0}
    class Client:
        calls=0
        def post(self,*args,**kwargs):
            self.calls+=1
            return Response()
    client=Client()
    monkeypatch.setattr(retrieval,'worker_client',lambda:client)
    monkeypatch.setattr(retrieval,'reranker',lambda: (_ for _ in ()).throw(AssertionError('Unexpected CPU fallback')))
    pairs=((33,'Evidence'),)
    assert retrieval.scores('Uncached query',pairs)==((2.5,),False)
    assert retrieval.scores('Uncached query',pairs)==((2.5,),True)
    assert client.calls==1


def test_retrieval_reports_uncached_scoring_time(monkeypatch):
    rows=[{'id':1,'title':'Report','body':'Evidence','entities':[],'rrf_score':.01}]
    monkeypatch.setattr(retrieval,'candidates',lambda *args:rows)
    monkeypatch.setattr(retrieval,'scores',lambda *args:((1.0,),False))
    ticks=iter([10.0,10.025,10.145])
    monkeypatch.setattr(retrieval.time,'perf_counter',lambda:next(ticks))
    result,timing=retrieve(None,lambda _:[], 'query')
    assert timing['rerank_ms']==120.0
    assert timing['total_ms']==145.0
    assert timing['rerank_cached'] is False
