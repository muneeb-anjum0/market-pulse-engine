from services.api.services import inference


def test_query_embedding_uses_the_worker_model(monkeypatch):
    class Response:
        def raise_for_status(self):
            return self

        def json(self):
            return {'embedding': [0.25, 0.5], 'backend': 'gpu'}

    class Client:
        def post(self, url, headers, json):
            assert url == 'http://worker:8001/embed'
            assert headers['x-worker-token'] == 'test-token'
            assert json['text'].endswith('query words')
            return Response()

    monkeypatch.setenv('WORKER_URL', 'http://worker:8001')
    monkeypatch.setenv('SYNTHESIS_TOKEN', 'test-token')
    monkeypatch.setattr(inference, 'client', lambda: Client())
    assert inference.embed_query('query words') == [0.25, 0.5]
