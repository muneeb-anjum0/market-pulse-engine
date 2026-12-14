from fastapi.testclient import TestClient
from api import main
client=TestClient(main.app)
def test_index(): assert client.get('/').status_code==200
def test_health(monkeypatch):
    monkeypatch.setattr(main,'query',lambda *a:[{'status':'done','count':3}])
    class Redis:
        def hgetall(self,k): return {'done':'3'} if k=='telemetry:queue' else {'timestamp':'1'}
    monkeypatch.setattr(main,'redis',lambda:Redis())
    assert client.get('/health').json()['queue']['done']==3
def test_validation():
    assert client.get('/search?q=a&sentiment=wrong').status_code==422
    assert client.get('/entities?limit=0').status_code==422
    assert client.get('/trends?hours=0').status_code==422
def test_trends(monkeypatch):
    monkeypatch.setattr(main,'trends',lambda hours:{'hours':hours,'sources':[]})
    assert client.get('/trends?hours=12').json()['hours']==12

def test_entities(monkeypatch):
    monkeypatch.setattr(main,'query',lambda *args:[{'entity':'NVIDIA','mentions':2}])
    assert client.get('/entities').json()[0]['mentions']==2

def test_search(monkeypatch):
    class Vector:
        def tolist(self): return [0.0]*768
    class Model:
        def encode(self,*args,**kwargs): return Vector()
    monkeypatch.setattr(main,'model',lambda:Model())
    def query(sql,args):
        assert args[1]=='positive'
        return [{'title':'GPU news','similarity':.9}]
    monkeypatch.setattr(main,'query',query)
    assert client.get('/search?q=GPU&sentiment=positive').json()[0]['similarity']==.9

def test_sources_include_zero_count_feeds(monkeypatch):
    monkeypatch.setattr(main,'query',lambda *args:[{'source':'lobsters','articles':23,'enriched':20,'last_ingested_at':None}])
    payload=client.get('/sources').json()
    assert len(payload['sources'])==23
    assert next(s for s in payload['sources'] if s['id']=='lobsters')['articles']==23
    assert next(s for s in payload['sources'] if s['id']=='techcrunch')['articles']==0
    assert payload['poll_interval_seconds']==300


def test_suggestions_are_backed_by_enriched_headlines(monkeypatch):
    rows=[{'id':i,'source':source,'title':f'Current headline {i}', 'entities':[]} for i,source in enumerate(['dawn','bbc_world','espn','techcrunch','marketwatch']*3)]
    monkeypatch.setattr(main,'query',lambda *args:rows)
    result=client.get('/suggestions').json()['suggestions']
    assert len(result)==9
    assert {'Pakistan','World/Middle East','Sports','Tech','Markets'} <= {s['category'] for s in result}
    assert all('Current headline' in s['text'] for s in result)

def test_suggestions_empty_database(monkeypatch):
    monkeypatch.setattr(main,'query',lambda *args:[])
    assert client.get('/suggestions').json()['suggestions']==[]

def test_health_preserves_refresh_timestamp(monkeypatch):
    class Redis:
        def hgetall(self,key):
            if key=='telemetry:queue': return {'done':'12'}
            if key=='telemetry:scraper': return {'timestamp':'1','last_refreshed_at':'2026-12-14T14:00:00.123456Z'}
            return {'timestamp':'1','cpu_util_pct':'15.5','ram_used_mb':'4096'}
    monkeypatch.setattr(main,'redis',lambda:Redis())
    result=client.get('/health').json()
    assert result['last_refreshed_at']=='2026-12-14T14:00:00.123456Z'
    assert result['gpu_worker']['cpu_util_pct']==15.5

def test_suggestions_normalize_entity_punctuation(monkeypatch):
    row={'id':1,'source':'techcrunch','title':'Current reporting','entities':[{'text':'Example'+chr(0x2014)+'Company','label':'ORG','score':.99}]}
    monkeypatch.setattr(main,'query',lambda *args:[row])
    suggestions=client.get('/suggestions').json()['suggestions']
    assert any(s.get('entity')=='Example, Company' for s in suggestions)
    assert all(chr(0x2014) not in s['text'] and chr(0x2013) not in s['text'] for s in suggestions)
