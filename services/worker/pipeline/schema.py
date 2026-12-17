import json
import re

OVERVIEW_KEYS = ('overview', 'summary', 'executive_summary', 'brief', 'tldr', 'headline_summary')
DEPTH_KEYS = ('in_depth', 'sections', 'analysis', 'details', 'points', 'takeaways', 'paragraphs', 'breakdown')


def field(data, keys, default=None):
    return next((data[key] for key in keys if key in data), default)


def markdown_sections(text):
    overview = []
    points = []
    current = overview
    for raw in text.splitlines():
        line = raw.strip()
        heading = line.strip('#* :')
        if heading.casefold() == 'overview':
            current = overview
        elif heading.casefold() in {'in-depth', 'in depth'}:
            current = None
        elif line.startswith('#') or (line.startswith('**') and line.endswith('**')):
            points.append({'heading': heading, 'body': '', 'sources': []})
            current = points[-1]
        elif line:
            if current is overview:
                overview.append(line)
            elif isinstance(current, dict):
                current['body'] += ' ' + line
            else:
                points.append({'heading': 'Reported Developments', 'body': line, 'sources': []})
                current = points[-1]
    if not overview or not points:
        raise ValueError('Missing briefing sections')
    return {'overview': ' '.join(overview), 'in_depth': points}


def normalize_output(text):
    text = re.sub(r'^\s*\x60\x60\x60(?:json|markdown)?\s*|\s*\x60\x60\x60\s*$', '', text.strip(), flags=re.I)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        try:
            data = json.loads(re.sub(r',\s*([}\]])', r'\1', text))
        except json.JSONDecodeError:
            if text.startswith(('{', '[')):
                # Keep a complete cited overview if generation stopped inside a later field.
                from pydantic_core import from_json
                partial = from_json(text, allow_partial=True)
                if not isinstance(partial, dict) or not isinstance(partial.get('overview'), str) or '[S' not in partial['overview']:
                    raise ValueError('Incomplete or malformed briefing JSON')
                return {'overview': partial['overview'], 'in_depth': []}
            return markdown_sections(text)
    for _ in range(4):
        if isinstance(data, dict) and len(data) == 1 and next(iter(data)) in {'response', 'result', 'output', 'report'}:
            data = next(iter(data.values()))
        else:
            break
    if isinstance(data, list):
        if len(data) < 2 or not isinstance(data[0], dict):
            raise ValueError('Missing opening section')
        data = {'overview': field(data[0], ('body', 'text', 'content', 'summary', 'description', 'body_text')),
                'in_depth': data[1:]}
    if not isinstance(data, dict):
        raise ValueError('Expected a briefing object')
    overview = field(data, OVERVIEW_KEYS)
    depth = field(data, DEPTH_KEYS)
    if not isinstance(overview, str) or not isinstance(depth, list):
        raise ValueError('Missing narrative fields')
    points = []
    for point in depth[:4]:
        if not isinstance(point, dict):
            raise ValueError('Expected an analysis object')
        heading = field(point, ('heading', 'title', 'topic', 'section', 'subtitle'))
        body = field(point, ('body', 'text', 'content', 'summary', 'description', 'body_text'))
        sources = field(point, ('sources', 'outlets', 'citations', 'cited_sources', 'references'), [])
        if isinstance(sources, str):
            sources = [sources]
        if not isinstance(heading, str) or not isinstance(body, str) or not isinstance(sources, list):
            raise ValueError('Invalid analysis fields')
        points.append({'heading': heading, 'body': body, 'sources': sources})
    return {'overview': overview, 'in_depth': points}
