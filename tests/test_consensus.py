from shared.evidence import filter_relevant, consensus_evidence, unique_articles
from worker.answer import format_answer


def article(index,source,title,score=4,summary=None,url=None):
    return {'id':index,'source':source,'source_name':source,'title':title,'summary':summary or title,
            'rerank_score':score,'url':url or f'https://example.com/{index}','sentiment_label':'negative'}


def test_event_filter_removes_warehouse_fire_and_media_freedom_tail():
    rows=[article(1,'dawn','Pakistan coal mine collapse kills 12 miners'),
          article(2,'bbc_world','Pakistan coal mine collapse kills 12 miners',3.5),
          article(3,'geo_news','Pakistan warehouse fire kills workers',2),
          article(4,'npr_world','Pakistan media freedom report',-4)]
    kept,metadata=filter_relevant('Pakistan coal mine collapse',rows)
    assert [row['id'] for row in kept]==[1,2]
    assert metadata['excluded_count']==2


def test_agreement_requires_distinct_publishers_and_matching_numbers():
    title='Pakistan coal mine collapse kills 12 miners'
    assert consensus_evidence([article(1,'dawn',title),article(2,'dawn_sport',title)])==[]
    assert all('12' not in c['text'] and '16' not in c['text'] for c in consensus_evidence([article(1,'dawn',title),article(2,'bbc_world',title.replace('12','16'))]))
    claims=consensus_evidence([article(1,'dawn',title),article(2,'bbc_world',title)])
    assert claims[0]['publisher_count']==2
    assert claims[0]['source_ids']==['S1','S2']


def test_overview_precedes_attributed_details_and_sources_are_unique():
    title='Pakistan coal mine collapse kills 12 miners'
    rows=[article(1,'dawn',title),article(2,'bbc_world',title),
          article(3,'geo_news','Pakistan coal mine rescue continues overnight')]
    result=format_answer('Overview\n'+title+' [S1][S2]\nAdditional reported details\nAccording to [S3], rescue continues overnight.',rows)
    assert [s['title'] for s in result['sections']]==['Overview','Additional reported details']
    assert '12 miners' in result['sections'][0]['paragraphs'][0]['claim']
    assert result['sections'][1]['paragraphs'][0]['claim'].startswith('According to')
    assert len(result['sources'])==3
    assert len({s['url'] for s in result['sources']})==3


def test_unsupported_consensus_is_replaced_with_honest_limit():
    rows=[article(1,'dawn','Pakistan coal mine collapse kills 12 miners'),
          article(2,'bbc_world','Pakistan coal mine collapse kills 16 miners')]
    result=format_answer('Overview\nAll sources confirm 16 deaths [S1][S2].',rows)
    assert '16 deaths' not in result['sections'][0]['paragraphs'][0]['claim']
    assert 'coal mine collapse' in result['sections'][0]['paragraphs'][0]['claim']


def test_duplicate_urls_tracking_and_article_ids_are_removed():
    rows=[article(1,'dawn','Mine rescue',url='https://example.com/story'),
          article(2,'dawn','Mine rescue',url='https://example.com/story?utm_source=rss#headline'),
          article(1,'dawn','Mine rescue',url='https://example.com/other')]
    assert len(unique_articles(rows))==1
    from worker.answer import sources
    assert len(sources(rows))==1


def test_single_source_cannot_be_promoted_to_overview():
    rows=[article(1,'dawn','Pakistan coal mine rescue continues overnight')]
    result=format_answer('Overview\nRescue continues overnight [S1].\nAdditional reported details\nAccording to [S1], rescue continues overnight.',rows)
    assert 'do not establish' in result['sections'][0]['paragraphs'][0]['claim']


def test_matching_words_do_not_corroborate_a_different_named_location():
    a=article(1,'dawn','Pakistan coal mine collapse kills 12 miners')
    b=article(2,'bbc_world','India coal mine collapse kills 12 miners')
    a['entities']=[{'text':'Pakistan','label':'LOC'}]
    b['entities']=[{'text':'India','label':'LOC'}]
    assert consensus_evidence([a,b])==[]


def test_disputed_counts_are_excluded_even_when_each_has_multiple_sources():
    rows=[article(1,'npr_world','Strong earthquake in northwest China kills at least 62'),
          article(2,'nyt_world','Earthquake in northwest China kills at least 62'),
          article(3,'bbc_world','China earthquake kills at least 61'),
          article(4,'al_jazeera','China earthquake kills at least 61')]
    claims=consensus_evidence(rows)
    assert claims
    assert all('61' not in claim['text'] and '62' not in claim['text'] for claim in claims)


def test_details_preserve_numeric_roles_and_source_attribution():
    rows=[article(1,'npr_world','China earthquake kills at least 62'),
          article(2,'dawn','China earthquake kills 61, injures 121')]
    result=format_answer('Overview\nEarthquake in China [S1][S2].\nAdditional reported details\nAccording to [S2], 121 injured brings the total casualties to 61.',rows)
    detail=' '.join(p['claim'] for s in result['sections'][1:] for p in s['paragraphs'])
    assert 'total casualties' not in detail
    assert 'kills 61, injures 121' in detail


def test_prose_has_reference_markers_and_only_the_directory_has_links():
    rows=[article(1,'dawn','Pakistan coal mine collapse kills 12 miners'),
          article(2,'bbc_world','Pakistan coal mine collapse kills 12 miners')]
    result=format_answer('Overview\nPakistan coal mine collapse kills 12 miners [S1][S2].',rows)
    prose=' '.join(p['markdown'] for s in result['sections'] for p in s['paragraphs'])
    assert '[S1]' in prose and '[S2]' in prose
    assert 'https://' not in prose
    assert len(result['sources'])==2
