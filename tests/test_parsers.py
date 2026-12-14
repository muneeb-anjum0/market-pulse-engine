from scrapers.parsers import clean_html,parse,normalize_url

def test_html():
    assert clean_html('<script>bad</script><p>Hello <b>world</b></p>')=='Hello world'
def test_feed():
    rows=parse('test','<rss version="2.0"><channel><item><title>One</title><link>https://example.com/a#x</link><description>&lt;p&gt;Body&lt;/p&gt;</description></item></channel></rss>')
    assert rows[0]['body']=='Body'
    assert rows[0]['url']=='https://example.com/a'
    assert len(rows[0]['external_id'])==64
def test_reddit():
    rows=parse('reddit_ml','''<feed xmlns="http://www.w3.org/2005/Atom"><entry>
      <title>New model</title><author><name>/u/alice</name></author>
      <link href="https://www.reddit.com/r/MachineLearning/comments/abc/new_model/"/>
      <updated>2026-12-14T12:00:00Z</updated>
      <content type="html">&lt;p&gt;Research&lt;/p&gt;</content>
    </entry></feed>''')
    assert rows[0]['body']=='Research'
    assert rows[0]['author']=='/u/alice'
    assert rows[0]['published_at'].tzinfo is not None

def test_invalid_url():
    import pytest
    with pytest.raises(ValueError): normalize_url('javascript:alert(1)')
def test_atom_timestamp():
    rows=parse('theverge','<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Tech</title><link href="https://example.com/atom"/><updated>2026-12-14T12:00:00Z</updated></entry></feed>')
    assert rows[0]['published_at'].year==2026
