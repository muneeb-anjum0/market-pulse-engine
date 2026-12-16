from services.shared.feeds import get_feeds


def test_feed_registry_hot_reloads_yaml(tmp_path, monkeypatch):
    path = tmp_path / 'feeds.yaml'
    path.write_text('feeds:\n  - id: first\n    name: First\n    urls: [https://example.com/rss]\n    enabled: true\n    category: Tech\n    rate_limit_seconds: 1.5\n')
    monkeypatch.setenv('FEEDS_FILE', str(path))
    assert [feed['id'] for feed in get_feeds()] == ['first']
    path.write_text('feeds:\n  - id: second\n    name: Second\n    urls: [https://example.org/rss]\n    enabled: true\n    category: World\n    rate_limit_seconds: 2\n')
    assert [feed['id'] for feed in get_feeds()] == ['second']


def test_disabled_feed_is_not_active():
    feeds = get_feeds()
    assert sum(feed['domain'] == 'news' for feed in feeds) >= 45
    assert sum(feed['domain'] == 'research' for feed in feeds) == 4
    assert all(feed['enabled'] for feed in feeds)
    assert all('rate_limit_seconds' in feed and 'category' in feed for feed in feeds)
