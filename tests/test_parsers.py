from services.scraper.parsers import clean_html,parse,normalize_url
from services.scraper.registry import INTERVAL, registry

def test_html():
    assert clean_html('<script>bad</script><p>Hello <b>world</b></p>')=='Hello world'
def test_feed():
    rows=parse('test','<rss version="2.0"><channel><item><title>One</title><link>https://example.com/a#x</link><description>&lt;p&gt;Body&lt;/p&gt;</description></item></channel></rss>')
    assert rows[0]['body']=='Body'
    assert rows[0]['url']=='https://example.com/a'
    assert len(rows[0]['external_id'])==64

def test_invalid_url():
    import pytest
    with pytest.raises(ValueError): normalize_url('javascript:alert(1)')
def test_atom_timestamp():
    rows=parse('theverge','<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Tech</title><link href="https://example.com/atom"/><updated>2026-12-14T12:00:00Z</updated></entry></feed>')
    assert rows[0]['published_at'].year==2026

import pytest

@pytest.mark.parametrize('source,url', [
    ('lobsters','https://lobste.rs/s/abc/story'),
    ('huggingface_blog','https://huggingface.co/blog/new-model'),
    ('nvidia_developer','https://developer.nvidia.com/blog/inference/'),
    ('marketwatch','https://www.marketwatch.com/story/markets'),
    ('devto_ai','https://dev.to/author/ai-news'),
])
def test_replacement_feeds(source,url):
    SOURCES = {key: feed['urls'] for key, feed in registry().items()}
    assert source in SOURCES
    feed=f'''<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><item>
    <title>AI &amp; markets</title><link>{url}</link>
    <dc:creator>Research team</dc:creator>
    <pubDate>Mon, 14 Dec 2026 12:00:00 GMT</pubDate>
    <content:encoded>&lt;p&gt;New &lt;b&gt;research&lt;/b&gt;&lt;/p&gt;</content:encoded>
    </item></channel></rss>'''
    row=parse(source,feed)[0]
    assert row['source']==source
    assert row['url']==url
    assert row['title']=='AI & markets'
    assert row['body']=='New research'
    assert row['author']=='Research team'
    assert row['published_at'].year==2026
    assert parse(source,feed)[0]['external_id']==row['external_id']

def test_no_reddit_sources():
    SOURCES = {key: feed['urls'] for key, feed in registry().items()}
    assert not any('reddit' in url for urls in SOURCES.values() for url in urls)

@pytest.mark.parametrize('source', ['dawn','geo_news','express_tribune','the_news','business_recorder','al_jazeera','bbc_world','npr_world','nyt_world','jerusalem_post','middle_east_monitor','middle_east_eye','espn','bbc_sport','dawn_sport'])
def test_regional_feed_registry_and_rss(source):
    assert INTERVAL == 300
    feed = registry()[source]
    assert feed['category'] in {'Pakistan', 'World/Middle East', 'Sports'}
    row=parse(source,'<rss version="2.0"><channel><item><title>Current news</title><link>https://example.com/news</link><description>Latest reporting</description></item></channel></rss>')[0]
    assert row['source']==source


def test_feed_metadata_and_publisher():
    from services.shared.article_text import clean_body, publisher
    body = 'Story.. Article URL: https://a.com Comments URL: https://b.org Points: 52 # Comments: 9'
    assert clean_body(body) == 'Story.'
    assert clean_body('Story. https://example.com') == 'Story.'
    row = dict(source='Headline', title='Headline', url='https://northmeadow.ai/story')
    assert publisher(row, {}) == 'northmeadow.ai'
