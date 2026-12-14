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
    assert len(payload['sources'])==10
    assert next(s for s in payload['sources'] if s['id']=='lobsters')['articles']==23
    assert next(s for s in payload['sources'] if s['id']=='techcrunch')['articles']==0
    assert payload['poll_interval_seconds']==90
