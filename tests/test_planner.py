import pytest
from fastapi.testclient import TestClient
from services.api.main import app
from services.api.routes import search
from services.api.services import planner, retrieval
from services.shared.planning import Plan, Question, normalize
from services.worker.pipeline.grounding import match_reference


@pytest.mark.parametrize('query,name', [('OpenAI','OpenAI'), ('any news on Open AI?', 'OpenAI'),
                                        ('triceps grow when?', 'triceps brachii'), ('creatine','creatine')])
def test_planner_contract(query, name, monkeypatch):
    question = Question(query=query, active_domain='research')
    result = normalize(question, Plan(intent='search', preferred_domain='research', entities=[],
                       keywords=[query], search_queries=[query], standalone_query=query))
    assert name in result.entities
    cache = {}
    monkeypatch.setattr(planner.search_cache, 'read', cache.get)
    def write(key, value, ttl):
        assert ttl == 3600
        cache[key] = value
    monkeypatch.setattr(planner.search_cache, 'write', write)
    class Response:
        status_code = 200
        def raise_for_status(self): return self
        def json(self): return result.model_dump()
    monkeypatch.setattr(planner.httpx, 'post', lambda *a, **kw: Response())
    assert planner.plan(question)[0] == result
    assert planner.plan(question)[1:] == ('cache', 0)


def test_bridge(monkeypatch):
    monkeypatch.setattr(search, 'plan', lambda q: (planner.timeout_plan(q), 'timeout', 4000))
    monkeypatch.setattr(search.search_cache, 'get', lambda *a: None)
    monkeypatch.setattr(search.search_cache, 'put', lambda *a: None)
    monkeypatch.setattr(search, 'augment', lambda *a: {'added':0, 'providers_available':0})
    monkeypatch.setattr(search, 'retrieve', lambda *a: ([{}], {'eligible_count':7}) if a[-1]=='news' else ([], {}))
    result = TestClient(app).get('/search',params=dict(q='any news on Open AI?',domain='research')).json()
    assert result['suggested_domain']=='news' and result['suggested_count']==7 and not result['articles']


def test_acronym(monkeypatch):
    plan = planner.timeout_plan(Question(query='triceps',active_domain='research'))
    monkeypatch.setattr(retrieval,'candidates',lambda *a,**kw:[dict(title='TRICEPS traffic control',id=1,direct_rank=1,rrf_score=1)])
    monkeypatch.setattr(retrieval,'scores',lambda *a: ([8],False))
    assert not retrieval.retrieve(None,lambda _:[],plan,domain='research')[0]
    for label,source in [('CNBC','CNBC Tech & Markets'),('Dawn News','Dawn')]:
        assert match_reference(label,[dict(source_name=source,title='Report')]) == [0]


def test_decode_followup_and_abstain():
    from services.shared.planning import decode_plan
    question = Question(query='what happened next?', active_domain='news',
                        history=[dict(prompt='Open AI', answer='A hearing was scheduled.')])
    result = decode_plan('["news","Open AI","OpenAI hearing","decision"]', question)
    assert result.entities == ['OpenAI']
    assert 'hearing' in result.standalone_query
    assert decode_plan('["out_of_scope"]', Question(query='2 + 2', active_domain='news')).intent == 'out_of_scope'


def test_counts_and_glow():
    from pathlib import Path
    src = Path('frontend/src')
    labels = (src / 'api.js').read_text()
    for pair in ("'study' : 'studies'", "'article' : 'articles'"):
        assert 'count === 1 ? ' + pair in labels
    assert 'interactive={false}' in (src / 'components/ChatDock.jsx').read_text()
    assert 'overflow: visible' in (src / 'theme.css').read_text()


def test_explicit_acronym_survives_planner_drift():
    from services.shared.planning import decode_plan
    question = Question(query='What happened with BISP payments?', active_domain='research')
    plan = decode_plan('["reporting","BISPS payments","payment delays"]', question)
    assert plan.preferred_domain == 'news'
    assert plan.entities == ['BISP']
    assert plan.search_queries == ['bisp payments']


def test_publisher_footnotes_cannot_bind_other_articles():
    from services.api.services.briefing import editorial_sections
    rows = [dict(id=i, source='dawn', title=f'Report {i} [0]', summary=f'Update {i} [S99]',
                 url=f'https://example.org/{i}') for i in (1, 2)]
    result = editorial_sections(rows)
    assert [c['article_id'] for c in result['overview'][0]['citations']] == [1, 2]
