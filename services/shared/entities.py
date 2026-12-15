"""Entity normalization shared by ingestion, migration and API presentation."""
import math
import re

NOISE = frozenset({'rev', 'grad', 'n', 'b', 'face', 'windows', 'english', 'api', 'gpu', 'dia'})

def clean_entity_text(value):
    text = re.sub(r'(?<=\w)\s*##\s*', '', str(value or ''))
    text = ' '.join(text.split()).strip(' ,;:')
    if '##' in text or len(text) < 3 or text.casefold() in NOISE:
        return None
    if not any(char.isalpha() for char in text):
        return None
    return text

def clean_entities(entities, source_text=None):
    # Reassemble continuation records before short-token/span filtering.
    assembled = []
    for original in entities:
        entity = dict(original)
        value = str(entity.get('text', entity.get('word', '')))
        label = entity.get('label', entity.get('entity_group'))
        if assembled and value.lstrip().startswith('##'):
            previous = assembled[-1]
            previous_label = previous.get('label', previous.get('entity_group'))
            contiguous = source_text is None or previous.get('end') == entity.get('start')
            if label == previous_label and contiguous:
                previous['text'] = str(previous.get('text', previous.get('word', ''))) + ' ' + value
                previous['score'] = min(float(previous.get('score', 0)), float(entity.get('score', 0)))
                if 'end' in entity:
                    previous['end'] = entity['end']
                continue
        assembled.append(entity)
    result = []
    seen = set()
    for entity in assembled:
        value = entity.get('text', entity.get('word', ''))
        start, end = entity.get('start'), entity.get('end')
        if source_text is not None and isinstance(start, int) and isinstance(end, int):
            if not 0 <= start < end <= len(source_text):
                continue
            # An entity span must not start/end halfway through a word.
            if start and source_text[start-1].isalnum() and source_text[start].isalnum():
                continue
            if end < len(source_text) and source_text[end-1].isalnum() and source_text[end].isalnum():
                continue
            value = source_text[start:end]
        text = clean_entity_text(value)
        label = entity.get('label', entity.get('entity_group'))
        score = float(entity.get('score', 0))
        if text is None or label not in {'ORG', 'MISC', 'PER', 'LOC'} or not math.isfinite(score) or score < .75:
            continue
        key = (text.casefold(), label)
        if key not in seen:
            result.append({'text': text, 'label': label, 'score': score})
            seen.add(key)
    return result
