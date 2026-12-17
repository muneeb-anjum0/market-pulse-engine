"""Run against a warm deployment with pytest -q tests/live_semantic.py -s."""
import json
import os

import httpx
import pytest

BASE = os.getenv('LIVE_API_URL', 'http://127.0.0.1:8000')
RSA = 'There was an issue on RSA encrpytion.'
CASES = [
    ('news', RSA), ('news', 'OpenAI'), ('news', 'AI lawsuit'),
    ('research', 'triceps grow when?'), ('research', 'Anything on triceps?'),
    ('research', 'How much daily creatine supports strength and muscle growth?'),
    ('research', 'any news on Open AI?'), ('news', '2 + 2'),
]


@pytest.mark.parametrize('domain,question', CASES)
def test_live(domain, question):
    with httpx.Client(base_url=BASE, timeout=150) as client:
        data = client.get('/api/search', params=dict(q=question, domain=domain, mode='summary')).raise_for_status().json()
        rows = data['articles']
        print(question, data['semantic_query'], [row['title'] for row in rows], flush=True)
        if question == '2 + 2':
            assert data['out_of_scope'] and not rows and not data['stream_url']
            return
        if question == 'any news on Open AI?':
            assert data['suggested_domain'] == 'news' and data['suggested_count'] and not rows
            return
        assert rows and data['mode_used'] == 'summary'
        if question == RSA:
            assert 'encryption' in data['semantic_query'].lower()
            assert all('rsa' in (row['title'] + row['excerpt']).lower() for row in rows)
        assert all(row['domain'] == domain and 'TRICEPS' not in row['title'] for row in rows)
        response = client.get(data['stream_url']).raise_for_status()
        events = [json.loads(line[5:]) for line in response.iter_lines() if line.startswith('data:')]
        assert events[-1]['event'] == 'done', events[-1]
        assert any(e.get('prose') and e.get('citations') for e in events)
        assert all(s['source'] != s['title'] for s in events[-1]['sources'])
        for fragment in ('Article URL:', 'Comments URL:', 'Points:', '# Comments:'):
            assert fragment not in response.text and fragment not in str(rows)
