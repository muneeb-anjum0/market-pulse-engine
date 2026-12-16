from pathlib import Path

from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from services.api.main import DIST, app

ROOT = Path(__file__).resolve().parents[1]


def test_production_bundle_and_spa_routes():
    assert (DIST / 'index.html').is_file(), 'Build the frontend first with npm ci and npm run build'
    client = TestClient(app)
    page = client.get('/')
    assert page.status_code == 200
    html = BeautifulSoup(page.text, 'html.parser')
    assert html.title.text.startswith('Vantage')
    assert html.select_one('#root')
    script = html.select_one('script[type=module]')['src']
    css = html.select_one('link[rel=stylesheet]')['href']
    bundle = client.get(script)
    assert bundle.status_code == 200
    assert 'vantage_domain' in bundle.text
    assert 'Peer-reviewed sports science' in bundle.text
    assert 'Real-time regional & tech news intelligence' in bundle.text
    stylesheet = client.get(css).text.lower()
    for token in ('#059669', '#10b981', '#ecfdf5', '#a7f3d0', '#1d4ed8', '#2563eb', '#eff6ff', '#bfdbfe'):
        assert token in stylesheet
    assert client.get('/conversation/example', headers={'Accept': 'text/html'}).text == page.text
    assert client.get('/api/missing', headers={'Accept': 'text/html'}).status_code == 404
    assert client.get('/assets/missing.js').status_code == 404


def test_no_standalone_html_templates():
    for directory in (ROOT / 'frontend', ROOT / 'services', ROOT / 'docs'):
        templates = [path for path in directory.rglob('*.html')
                     if not {'node_modules', 'dist'}.intersection(path.parts)]
        assert not templates


def test_research_sources_are_scoped(monkeypatch):
    from services.api.routes import analytics
    def query(sql, args):
        assert 'WHERE a.domain=%s' in sql
        assert args == ('research',)
        return [{'source': 'pubmed', 'articles': 8, 'enriched': 7}]
    monkeypatch.setattr(analytics, 'query', query)
    response = TestClient(app).get('/sources?domain=research').json()
    assert all(feed['domain'] == 'research' for feed in response['sources'])
    assert next(feed for feed in response['sources'] if feed['id'] == 'pubmed')['articles'] == 8


def test_built_border_contains_webgl2_and_persistent_canvas():
    client = TestClient(app)
    html = BeautifulSoup(client.get('/').text, 'html.parser')
    bundle = client.get(html.select_one('script[type=module]')['src']).text
    assert 'webgl2' in bundle and 'electric-border__canvas' in bundle and 'webglcontextrestored' in bundle
