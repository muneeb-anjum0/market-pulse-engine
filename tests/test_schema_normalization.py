import json
from pathlib import Path

import pytest
import yaml

from services.worker.pipeline.schema import normalize_output

POINT = {'title': 'Emergency response', 'text': 'Rescuers arrived. [S2]', 'citations': ['S2']}


@pytest.mark.parametrize('wrapper', ['response', 'result', 'output', 'report'])
@pytest.mark.parametrize('overview', ['summary', 'executive_summary', 'brief', 'tldr', 'headline_summary'])
@pytest.mark.parametrize('depth', ['sections', 'analysis', 'details', 'points', 'takeaways', 'paragraphs', 'breakdown'])
def test_root_and_key_variants(wrapper, overview, depth):
    result = normalize_output(json.dumps({wrapper: {overview: 'Police opened an inquiry. [S1]', depth: [POINT]}}))
    assert result['overview'].startswith('Police')
    assert result['in_depth'][0] == {'heading':'Emergency response','body':'Rescuers arrived. [S2]','sources':['S2']}


def test_section_list_and_markdown():
    result = normalize_output(json.dumps([{'text':'An inquiry began. [S1]'}, POINT]))
    assert result['overview'] == 'An inquiry began. [S1]'
    result = normalize_output('## OVERVIEW\nAn inquiry began. [S1]\n**IN-DEPTH**\n### Emergency response\nRescuers arrived. [S2]')
    assert result['in_depth'][0]['body'].strip() == 'Rescuers arrived. [S2]'


def test_compose_preserves_external_volume_names():
    compose = yaml.safe_load(Path('docker-compose.yml').read_text())
    for key, value in compose['volumes'].items():
        assert value == {'name': 'market-pulse-engine_' + key, 'external': True}
