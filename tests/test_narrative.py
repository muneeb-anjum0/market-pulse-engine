from services.api.services.narrative import summary_snippet, format_article


def test_summary_removes_markup_and_prohibited_punctuation():
    value = summary_snippet('<script>noise</script><p>GPU'+chr(0x2014)+'inference &amp; AI'+chr(0x2013)+'news</p>', '')
    assert value == 'GPU, inference & AI to news'


def test_summary_is_bounded_and_falls_back_to_headline():
    assert summary_snippet('', 'A useful headline') == 'A useful headline'
    assert len(summary_snippet('Research advances. '*100, '')) <= 240
    row = format_article({'title':'A headline','body':'A useful source summary','entities':[]})
    assert row['summary']=='A useful source summary'
    assert 'body' not in row


def test_source_url_preserves_unicode_punctuation_as_encoding():
    result = format_article({'title':'GPU'+chr(0x2014)+'news', 'url':'https://example.com/gpu'+chr(0x2013)+'news'})
    assert result['title']=='GPU, news'
    assert result['url']=='https://example.com/gpu%E2%80%93news'
