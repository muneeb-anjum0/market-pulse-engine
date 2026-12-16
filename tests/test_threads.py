from contextlib import contextmanager
from uuid import uuid4

from fastapi.testclient import TestClient

from services.api.main import app
from services.api.routes import threads


def test_thread_routes_reject_invalid_ids_and_whitespace():
    client = TestClient(app)
    assert client.get('/api/threads/not-a-uuid').status_code == 422
    assert client.post('/api/threads', json={'prompt':' '}).status_code == 422
    assert client.patch('/api/threads/'+str(uuid4()), json={'title':' '}).status_code == 422


def test_atomic_save_keeps_complete_assistant_payload(monkeypatch):
    calls=[]
    identifier=uuid4()
    class Result:
        def fetchone(self): return {'id':identifier,'title':'Saved question'}
    class Connection:
        @contextmanager
        def transaction(self): yield
        def execute(self,sql,args=()): calls.append((sql,args));return Result()
    class Pool:
        @contextmanager
        def connection(self): yield Connection()
    monkeypatch.setattr(threads,'get_pool',lambda:Pool())
    payload={'mode':'summary','briefing':{'sentiments':{'negative':2}},'html':'<p>Verified response</p>'}
    response=TestClient(app).post('/api/threads',json={'prompt':'Saved question','content':'Verified response','payload':payload})
    assert response.status_code==200
    assistant=next(args for sql,args in calls if "'assistant'" in sql)
    assert assistant[3].obj==payload
    assert any('UPDATE chat_threads' in sql for sql,args in calls)


def test_search_rename_pin_delete_and_hydration(monkeypatch):
    identifier=uuid4()
    calls=[]
    saved={'id':identifier,'title':'A conversation','pinned':True,'messages':[]}
    class Result:
        def fetchone(self): return dict(saved)
        def fetchall(self): return [{'role':'assistant','content':'Saved answer','payload':{'mode':'summary','briefing':{'overview':[]}}}]
    class Connection:
        def execute(self,sql,args=()): calls.append((sql,args));return Result()
    class Pool:
        @contextmanager
        def connection(self): yield Connection()
    monkeypatch.setattr(threads,'get_pool',lambda:Pool())
    client=TestClient(app)
    assert client.get('/api/threads?q=needle').status_code==200
    assert calls[-1][1]==('news','needle','%needle%','%needle%')
    assert "AND m.role='user' ORDER BY m.created_at DESC" in calls[-1][0]
    result=client.get('/api/threads/'+str(identifier)).json()
    assert result['messages'][0]['payload']['mode']=='summary'
    assert client.patch('/api/threads/'+str(identifier),json={'title':'Renamed','pinned':True}).status_code==200
    assert calls[-1][1]==('Renamed',True,identifier)
    assert client.delete('/api/threads/'+str(identifier)).status_code==204
    assert 'DELETE FROM chat_threads' in calls[-1][0]


def test_thread_domains_are_filtered_and_saved_without_conversion(monkeypatch):
    calls = []
    thread_id = uuid4()

    class Result:
        def fetchone(self):
            if 'SELECT * FROM chat_threads' in sql_holder[-1]:
                return {'id': thread_id, 'domain': 'research', 'title': 'Study question'}
            return {'id': thread_id, 'domain': 'research', 'title': 'Study question'}
        def fetchall(self): return []

    sql_holder = []
    class Connection:
        @contextmanager
        def transaction(self): yield
        def execute(self, sql, args=()):
            sql_holder.append(sql)
            calls.append((sql, args))
            return Result()
    class Pool:
        @contextmanager
        def connection(self): yield Connection()
    monkeypatch.setattr(threads, 'get_pool', lambda: Pool())
    client = TestClient(app)

    assert client.get('/api/threads?domain=news').status_code == 200
    assert calls[-1][1][0] == 'news'
    assert 't.domain=%s' in calls[-1][0]
    assert client.get('/api/threads?domain=research').status_code == 200
    assert calls[-1][1][0] == 'research'
    assert client.get(f'/api/threads/{thread_id}?domain=news').status_code == 404
    assert client.post('/api/threads', json={'domain': 'archive', 'prompt': 'Wrong domain'}).status_code == 422

    response = client.post('/api/threads', json={
        'thread_id': str(thread_id), 'turn_id': str(uuid4()), 'domain': 'news',
        'prompt': 'A new question', 'content': 'Answer', 'payload': {},
    })
    assert response.status_code == 409
    assert not any('UPDATE chat_threads' in sql for sql, _ in calls)


def test_new_thread_persists_its_domain(monkeypatch):
    calls = []
    class Result:
        def fetchone(self): return {'id': uuid4(), 'domain': 'research', 'title': 'Research topic'}
    class Connection:
        @contextmanager
        def transaction(self): yield
        def execute(self, sql, args=()): calls.append((sql, args)); return Result()
    class Pool:
        @contextmanager
        def connection(self): yield Connection()
    monkeypatch.setattr(threads, 'get_pool', lambda: Pool())
    response = TestClient(app).post('/api/threads', json={
        'domain': 'research', 'prompt': 'Research topic', 'content': 'Answer', 'payload': {},
    })
    assert response.status_code == 200
    insert = next(args for sql, args in calls if 'INSERT INTO chat_threads' in sql)
    assert insert[-1] == 'research'
