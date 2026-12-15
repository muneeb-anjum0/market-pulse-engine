from services.shared.entities import clean_entities, clean_entity_text

def test_wordpieces_and_noise():
    assert clean_entity_text('N ##VID ##IA') == 'NVIDIA'
    for value in ('##vidia', 'Rev', 'Grad', 'N', 'B', 'AI', '42'):
        assert clean_entity_text(value) is None
    assert clean_entity_text('AMD') == 'AMD'

def test_offsets_and_confidence():
    text='NVIDIA infrastructure'
    entities=[{'word':'N ##VIDIA','entity_group':'ORG','score':.99,'start':0,'end':6},
              {'word':'vidia','entity_group':'ORG','score':.99,'start':1,'end':6},
              {'text':'NVIDIA','label':'ORG','score':.9},
              {'text':'Microsoft','label':'ORG','score':.5}]
    assert clean_entities(entities,text)==[{'text':'NVIDIA','label':'ORG','score':.99}]

def test_continuation_records_merge_before_short_token_filter():
    entities=[{'word':'N','entity_group':'ORG','score':.99,'start':0,'end':1},
              {'word':'##VIDIA','entity_group':'ORG','score':.98,'start':1,'end':6}]
    assert clean_entities(entities,'NVIDIA makes GPUs') == [
        {'text':'NVIDIA','label':'ORG','score':.98}]
    assert entities[0]['word']=='N'  # Normalization must not mutate model output.

def test_generic_leaderboard_noise():
    for text in ('Face','Windows','English','API','GPU','DIA'):
        assert clean_entity_text(text) is None
