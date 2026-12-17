import pytest
from services.shared.evidence import consensus_evidence, unique_articles
from services.worker.pipeline.answer import format_answer, format_generated_json


def article(index,source,title,score=4,summary=None,url=None):
    return {'id':index,'source':source,'source_name':source,'title':title,'summary':summary or title,
            'rerank_score':score,'url':url or f'https://example.com/{index}','sentiment_label':'negative'}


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
    from services.worker.pipeline.answer import sources
    assert len(sources(rows))==1


def test_single_source_overview_preserves_attribution_without_canned_disclaimer():
    rows=[article(1,'dawn','Pakistan coal mine rescue continues overnight')]
    result=format_answer('Overview\nRescue continues overnight [S1].\nAdditional reported details\nAccording to [S1], rescue continues overnight.',rows)
    assert 'Rescue continues overnight' in result['sections'][0]['paragraphs'][0]['claim']


def test_matching_words_do_not_corroborate_a_different_named_location():
    a=article(1,'dawn','Pakistan coal mine collapse kills 12 miners')
    b=article(2,'bbc_world','India coal mine collapse kills 12 miners')
    a['entities']=[{'text':'Pakistan','label':'LOC'}]
    b['entities']=[{'text':'India','label':'LOC'}]
    assert consensus_evidence([a,b])==[]


def test_generated_summary_accepts_long_repository_citations():
    row = {
        'id': 1, 'source': 'openalex', 'source_name': 'Stirling Online Research Repository (University of Stirling) (2020)',
        'aliases': ['Stirling Online Research Repository (University of Stirling) (2020)'],
        'journal': 'Stirling Online Research Repository', 'publication_year': 2020,
        'title': 'Creatine improves strength during resistance training',
        'summary': 'Participants taking creatine gained 5% greater strength during resistance training.',
        'excerpt': 'Participants taking creatine gained 5% greater strength during resistance training.',
        'url': 'https://example.com/study', 'sentiment_label': 'neutral', 'entities': [],
    }
    output = ('{"overview":"Participants taking creatine gained 5% greater strength during resistance training [S1].",'
              '"in_depth":[{"heading":"Key Findings",'
              '"body":"The study reported a 5% greater strength gain among participants taking creatine [S1].",'
              '"sources":["Stirling Online Research Repository"]}]}')
    result = format_generated_json(output, [row])
    assert result['sections'][0]['paragraphs'][0]['citations'][0]['url'] == row['url']
    assert result['in_depth'][0]['citations'][0]['source'] == row['source_name']


def test_empty_analysis_cannot_pass_as_generated():
    row = article(1, 'pubmed', 'Creatine supplementation and muscle strength')
    row.update(domain='research', source_name='Sports Nutrition Journal (2024)',
               journal='Sports Nutrition Journal', publication_year=2024,
               excerpt='Creatine supplementation improved strength in resistance-trained adults. The review also examined changes in lean muscle mass across the training period.',
               summary='Creatine supplementation improved strength in resistance-trained adults.')
    with pytest.raises(ValueError):
        format_generated_json('{"overview":"The evidence has several important implications for readers.","in_depth":[]}', [row])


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


def test_prose_resolves_reference_markers_to_verified_inline_links():
    rows=[article(1,'dawn','Pakistan coal mine collapse kills 12 miners'),
          article(2,'bbc_world','Pakistan coal mine collapse kills 12 miners')]
    result=format_answer('Overview\nPakistan coal mine collapse kills 12 miners [S1][S2].',rows)
    prose=' '.join(p['markdown'] for s in result['sections'] for p in s['paragraphs'])
    assert '[S1]' not in prose and '[S2]' not in prose
    assert '[dawn](https://example.com/1)' in prose
    assert '[bbc_world](https://example.com/2)' in prose
    assert len(result['sources'])==2


def test_paraphrased_multi_source_overview_is_not_vetoed_by_empty_agreement_hints():
    rows=[article(1,'dawn','Cabinet commissions attack inquiry'),
          article(2,'bbc_world','Ministers approve investigation into security failures')]
    result=format_answer('Overview\nThe government approved an investigation into the attack and the security failures surrounding it [S1][S2].',rows)
    overview=result['sections'][0]['paragraphs'][0]
    assert 'government approved an investigation' in overview['claim']
    assert 'do not establish' not in overview['claim']
    assert len(overview['citations'])==2
    assert '[S1]' not in overview['markdown']


def test_tenth_source_marker_resolves_and_all_ten_sources_are_retained():
    rows=[article(i,f'outlet_{i}',f'Ministers approved an inquiry into the attack, development {i}') for i in range(1,11)]
    result=format_answer('Overview\nMinisters approved an inquiry into the attack [S1][S10].',rows)
    overview=result['sections'][0]['paragraphs'][0]
    assert '[outlet_10](https://example.com/10)' in overview['markdown']
    assert '[S10]' not in overview['claim']
    assert [source['article_id'] for source in result['sources']]==list(range(1,11))


def test_private_worker_accepts_all_ten_passages():
    import pytest
    from pydantic import ValidationError
    from services.worker.pipeline.synthesis import Request
    rows=[article(i,f'outlet_{i}',f'Inquiry report {i}') for i in range(1,11)]
    request=Request(query='Cabinet inquiry',articles=rows)
    assert len(request.articles)==10
    with pytest.raises(ValidationError):
        Request(query='Cabinet inquiry',articles=rows+[article(11,'outlet_11','Report 11')])


def test_adjacent_outlet_names_are_replaced_by_links_without_repeated_captions():
    rows=[article(1,'dawn','Cabinet approves attack inquiry'),article(2,'bbc_world','Cabinet approves attack inquiry')]
    result=format_answer('Overview\nCabinet approves attack inquiry according to dawn [S1] and bbc_world [S2].',rows)
    text=result['sections'][0]['paragraphs'][0]['claim']
    assert text.count('dawn')==1
    assert text.count('bbc_world')==1


def test_overview_drops_invented_angles_without_requiring_agreement_packets():
    rows=[article(1,'dawn','Cabinet approves attack inquiry'),
          article(2,'bbc_world','Ministers investigate security failures surrounding the attack')]
    result=format_answer('Overview\nThe cabinet approved an inquiry into the attack [S1][S2]. Critics demanded compensation for damaged homes and lifetime pensions.',rows)
    overview=result['sections'][0]['paragraphs'][0]['claim']
    assert 'approved an inquiry' in overview
    assert 'lifetime pensions' not in overview


def test_overview_omits_an_invented_duration_without_rejecting_shared_facts():
    rows=[article(1,'dawn','The cabinet approved an inquiry into the attack'),
          article(2,'bbc_world','The cabinet approved an inquiry into the attack')]
    result=format_answer('Overview\nThe cabinet approved an inquiry into the attack [S1][S2]. The cabinet approved the attack inquiry after months of deliberation.',rows)
    overview=result['sections'][0]['paragraphs'][0]['claim']
    assert 'approved an inquiry' in overview
    assert 'months of deliberation' not in overview


def test_in_depth_retains_grounded_subsections_and_resolved_links():
    rows=[article(1,'dawn','Cabinet approves attack inquiry'),article(2,'bbc_world','Ministers investigate security failures surrounding the attack')]
    result=format_answer('Overview\nCabinet approves attack inquiry [S1].\nIn-Depth\nKey Developments & Context\nMinisters investigate security failures surrounding the attack [S2].',rows)
    depth=next(section for section in result['sections'] if section['title']=='In-Depth')
    assert depth['paragraphs'][0]['lead']=='Key Developments & Context'
    assert '[S2]' not in depth['paragraphs'][0]['markdown']
    assert 'https://example.com/2' in depth['paragraphs'][0]['markdown']


def test_visuals_require_comparable_evidence_and_honor_model_selection():
    from services.shared.visuals import plan_visuals

    rows = [article(1, 'dawn', 'Cabinet approves an inquiry'),
            article(2, 'bbc_world', 'Ministers announce an investigation')]
    assert plan_visuals(rows) == []
    rows[0]['summary'] = 'The survey reached 20% of eligible domestic voters.'
    rows[1]['summary'] = 'The survey reached 35% of eligible domestic voters.'
    chart, = plan_visuals(rows)
    assert chart['type'] == 'comparison_bar'
    assert [item['value'] for item in chart['items']] == [20, 35]
    answer = format_answer('Overview\nCabinet approves an inquiry [S1].\n{"visuals":[]}', rows)
    assert answer['visuals'] == []


def test_event_relevance_uses_neural_review(monkeypatch):
    from services.api.services import retrieval
    rows = [dict(title='Police station attacked in '+city, id=i, similarity=.75, entities=[])
            for i, city in enumerate(['Karachi', 'Khairpur'])]
    monkeypatch.setattr(retrieval, 'candidates', lambda *a, **kw: rows)
    monkeypatch.setattr(retrieval, 'scores', lambda *a: ([2, 1], False))
    monkeypatch.setattr(retrieval, 'review', lambda query, pool: pool[1:])
    result, _ = retrieval.retrieve(None, lambda text: [], 'Khairpur police station')
    assert [row['id'] for row in result] == [1]


def test_qwen_idle_expiry_is_disabled_at_zero():
    from services.worker.pipeline.synthesis import idle_expired

    assert not idle_expired(0, 3600, 0)
    assert not idle_expired(10, 39, 30)
    assert idle_expired(10, 40, 30)


def test_qwen_placement_budget_and_syndication_deduplication():
    from services.worker.pipeline.prompting import deduplicate_context
    from services.worker.pipeline.synthesis import offload_settings

    assert offload_settings() == {
        'device_map': 'auto', 'max_memory': {0: '4200MiB', 'cpu': '10GiB'},
        'offload_folder': '/tmp/vantage_offload',
    }
    rows = [article(1, 'dawn', 'Cabinet opens investigation', summary='Same wire excerpt.'),
            article(2, 'bbc_world', 'Investigation begins', summary='Same wire excerpt.')]
    assert deduplicate_context(rows) == rows


def test_generated_depth_drops_overview_sentence_repetition():
    rows = [article(1, 'dawn', 'Police confirmed two people died.'),
            article(2, 'bbc_world', 'Rescue crews transported eight injured people to hospital.')]
    result = format_answer(
        'Overview\nPolice confirmed two people died. [S1]\nIn-Depth\n'
        '### Emergency response\nPolice confirmed two people died. '
        'Rescue crews transported eight injured people to hospital. [S2]',
        rows, require_generated=True,
    )
    assert result['in_depth'][0]['prose'] == 'Rescue crews transported eight injured people to hospital.'
    assert result['in_depth'][0]['citations'][0]['article_id'] == 2


def test_generated_outlet_heading_and_mislabeled_marker_are_corrected():
    rows = [
        article(1, 'Business Recorder', 'Police opened an inquiry after the blast'),
        article(2, 'The Express Tribune', 'Rescue workers moved the wounded to hospital'),
    ]
    result = format_answer(
        'Overview\nPolice opened an inquiry after the blast. [S1]\n'
        'In-Depth\n### The Express Tribune Report:\n'
        'The Express Tribune reported rescue workers moved the wounded to hospital. [S1]',
        rows, require_generated=True,
    )
    point = result['in_depth'][0]
    assert point['lead'] in {'Conflicting Details & Accounts', 'Casualties & Emergency Response'}
    assert [citation['article_id'] for citation in point['citations']] == [2]


def test_json_summary_rejects_malformed_output_and_removes_nested_fragments():
    import json
    import pytest
    from services.worker.pipeline.answer import format_generated_json

    rows = [
        article(1, 'dawn', 'Police opened an inquiry after the blast'),
        article(2, 'bbc_world', 'Rescue workers transported the injured to hospital'),
    ]
    data = {
        'overview': 'Police opened an inquiry after the blast. [S1] {"visuals": [',
        'in_depth': [{
            'heading': 'Emergency response',
            'body': 'Rescue workers transported the injured to hospital. ["junk"]',
            'sources': ['S2'],
        }],
    }
    answer = format_generated_json(json.dumps(data), rows)
    assert answer['overview'][0]['prose'] == 'Police opened an inquiry after the blast.'
    assert answer['in_depth'][0]['prose'] == 'Rescue workers transported the injured to hospital.'
    assert answer['in_depth'][0]['citations'][0]['article_id'] == 2
    with pytest.raises(ValueError):
        format_generated_json('{"overview":"unfinished"', rows)
    assert format_generated_json(json.dumps({**data, 'visuals': []}), rows)['in_depth']


def test_summary_recovers_trailing_comma_without_json_leakage():
    import json
    from services.worker.pipeline.answer import format_generated_json
    rows = [article(1, 'Dawn', 'Police opened an inquiry'), article(2, 'Geo News', 'Rescue crews moved injured people to hospital')]
    payload = {'overview':'Police opened an inquiry. [S1]', 'in_depth':[{'heading':'Emergency response', 'body':'Rescue crews moved injured people to hospital.', 'sources':['S2']}]}
    text = json.dumps(payload)[:-1] + ',}'
    result = format_generated_json(text, rows)
    assert result['in_depth'][0]['prose'] == 'Rescue crews moved injured people to hospital.'
    assert not any(char in result['overview'][0]['prose'] for char in '{}[]')


@pytest.mark.parametrize('payload', ['{"overview":', '{"overview":"broken "quote", "in_depth":[]}', '{"overview":{},"in_depth":[]}'])
def test_unsafe_json_cannot_reach_narrative(payload):
    from services.worker.pipeline.answer import format_generated_json
    with pytest.raises(ValueError):
        format_generated_json(payload, [])


def test_research_summary_binds_both_studies():
    rows = [
        article(1, 'Training Journal', 'Elbow extension training increased triceps muscle thickness.'),
        article(2, 'Sports Medicine', 'Resistance training increased triceps muscle strength.'),
    ]
    for row in rows:
        row['domain'] = 'research'
    answer = format_generated_json(
        '{"overview":"Training increased triceps muscle thickness and strength. [S1][S2]",'
        '"in_depth":[{"heading":"Training methods","body":"The first study used elbow extension training.",'
        '"sources":["S1"]}]}', rows)
    overview = answer['sections'][0]['paragraphs'][0]
    assert {link['url'] for link in overview['citations']} == {row['url'] for row in rows}


def test_repeated_details_do_not_discard_cited_overview():
    import json
    fact = 'Resistance training increased triceps muscle strength.'
    rows = [article(1, 'Sports Medicine', fact)]
    answer = format_generated_json(json.dumps({
        'overview': fact + ' [S1]',
        'in_depth': [{'heading': 'Study results', 'body': fact, 'sources': ['S1']}],
    }), rows)
    assert answer['overview'][0]['citations'][0]['article_id'] == 1
    assert not answer['in_depth']


def test_plain_summary_keeps_sentence_attribution_without_json():
    from services.worker.pipeline.answer import format_summary
    rows = [article(1, 'dawn', 'Flooding closed schools in the capital.'),
            article(2, 'geo_news', 'Rescue teams evacuated residents overnight.')]
    result = format_summary('Overview\nFlooding closed schools in the capital. [S1]\n'
                            'In-Depth\n### Emergency response\nRescue teams evacuated residents overnight. [S2]', rows)
    assert result['overview'][0]['citations'][0]['article_id'] == 1
    assert result['in_depth'][0]['citations'][0]['article_id'] == 2
