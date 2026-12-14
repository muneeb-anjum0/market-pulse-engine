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


def test_grounding_rejects_invalid_citations_and_numbers():
    rows=[{'id':5,'title':'Company opens 3 research centers','summary':'Company opens research centers for new AI infrastructure.','url':'https://example.com/story'}]
    assert validate_line('Company opens 3 research centers [1]',rows)['citations'][0]['article_id']==5
    assert validate_line('Company opens 99 research centers [1]',rows) is None
    assert validate_line('Company opens 3 research centers [2]',rows) is None
    assert validate_line('Company secretly acquires unknown overseas competitors [1]',rows) is None

def test_grounding_checks_alphanumeric_model_sizes():
    rows=[{'id':1,'title':'Local 3B model supports research workloads','summary':'Local 3B model supports research workloads.','url':'https://example.com'}]
    assert validate_line('Local 3B model supports research workloads [1]',rows)
    assert validate_line('Local 9B model supports research workloads [1]',rows) is None


def test_neural_pair_cache_reports_real_hits(monkeypatch):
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
