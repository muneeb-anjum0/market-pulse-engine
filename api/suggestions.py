"""Build current prompts from enriched reporting rather than static topics."""
from collections import Counter
import random
from api.narrative import plain_text
from shared.entities import clean_entities
from shared.feeds import FEEDS


def build_suggestions(rows, limit=9):
    categories = {feed['id']: feed['category'] for feed in FEEDS}
    prompts = []
    seen = set()
    groups = {}
    for row in rows:
        groups.setdefault(categories.get(row['source'], 'Tech'), []).append(row)
    # Round-robin categories before adding extra headlines from prolific sources.
    for index in range(max((len(group) for group in groups.values()), default=0)):
        for category, group in groups.items():
            if index >= len(group):
                continue
            row = group[index]
            title = plain_text(row['title'])[:160].rstrip()
            key = title.casefold()
            if not title or key in seen:
                continue
            seen.add(key)
            prompts.append({'text': f'What is the latest context on "{title}"?',
                            'category': category, 'article_id': row['id'], 'source': row['source']})
    entities = Counter(plain_text(entity['text']) for row in rows for entity in clean_entities(row.get('entities', []))
                       if entity['label'] in {'ORG', 'MISC'})
    if entities:
        top = entities.most_common(3)
        for name, _ in top:
            prompts.insert(min(len(prompts), 3), {'text': f'What is recent reporting saying about {name}?',
                                                 'category': 'Trending entities', 'entity': name})
    # Sample a broader category-balanced pool so reshuffles are fresh without
    # allowing a large archive feed to dominate the candidate set.
    pool = prompts[:27]
    chosen = []
    for category in groups:
        candidates = [prompt for prompt in pool if prompt['category'] == category]
        if candidates:
            chosen.append(random.choice(candidates))
    entity_prompts = [prompt for prompt in pool if prompt['category'] == 'Trending entities']
    if entity_prompts and len(chosen) < limit:
        chosen.append(random.choice(entity_prompts))
    remaining = [prompt for prompt in pool if prompt not in chosen]
    random.shuffle(remaining)
    chosen.extend(remaining[:max(0, limit-len(chosen))])
    random.shuffle(chosen)
    return chosen[:limit]
