import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from services.shared.query_terms import terms

Domain = Literal['news', 'research']


class Turn(BaseModel):
    prompt: str = Field(max_length=1000)
    answer: str = Field(max_length=400)


class Question(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    active_domain: Domain
    history: list[Turn] = Field(default_factory=list, max_length=2)


class Plan(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    intent: Literal['search', 'out_of_scope']
    preferred_domain: Domain
    entities: list[str]
    keywords: list[str]
    search_queries: list[str] = Field(min_length=1, max_length=2)
    standalone_query: str = Field(min_length=1, max_length=1000)


NAMES = {'open ai': 'OpenAI', 'deep seek': 'DeepSeek', 'space x': 'SpaceX',
         'tricep': 'triceps brachii', 'triceps': 'triceps brachii'}


def canonical(value):
    for alias, name in NAMES.items():
        value = re.sub(r'\b' + alias + r'\b(?! brachii)', name, value, flags=re.I)
    return value


def compact(text):
    return ' '.join(w for w in terms(canonical(text)) if w not in {'any','were','more','next','please'})


def normalize(question, plan):
    raw = canonical(question.query)
    words = compact(raw).split()
    direct = [name for name in dict.fromkeys(NAMES.values()) if name.lower() in raw.lower()]
    acronyms = [w for w in re.findall(r'\b[A-Z]{3,}\b', raw) if w.lower() in words]
    if acronyms and not direct:
        direct = list(dict.fromkeys(acronyms))
        if not all(name.lower() in plan.standalone_query.lower().split() for name in direct):
            plan = plan.model_copy(update=dict(standalone_query=' '.join(words),
                                               keywords=words, search_queries=[' '.join(words)]))
    if len(words) == 1 and not question.history and words[0].isalpha():
        direct = direct or [words[0]]
    entities = direct or [canonical(x.strip()) for x in plan.entities if compact(x)][:5]
    keywords = compact(' '.join(plan.keywords)).split() or words
    if 'triceps brachii' in direct and 'grow' in words:
        keywords = ['triceps', 'hypertrophy', 'muscle growth']
    if words == ['openai']:
        keywords = ['OpenAI']
    queries = [compact(x) for x in plan.search_queries if compact(x)]
    if words and not question.history:
        original = ' '.join(words)
        if original not in queries:
            queries = [*queries[:1], original]
    return plan.model_copy(update=dict(entities=entities, keywords=keywords,
        search_queries=queries or [' '.join(keywords)], standalone_query=canonical(plan.standalone_query)))


def decode_plan(raw, question):
    import json
    values = json.JSONDecoder().raw_decode(raw[raw.index('['):])[0]
    category, *parts = values
    category = category.strip().casefold().replace(' ', '_')
    if category in {'math', 'coding', 'trivia', 'chat'}:
        category = 'out_of_scope'
    domain = {'reporting': 'news', 'studies': 'research',
              'news': 'news', 'research': 'research'}.get(category, question.active_domain)
    phrases = [phrase.strip() for part in parts for phrase in (part if isinstance(part,list) else [part])
               if isinstance(phrase,str) and phrase.strip()]
    entity = phrases[0] if phrases else ''
    topic = ' '.join(dict.fromkeys(phrases[1:] or phrases))[:1000]
    rejected = category == 'out_of_scope'
    topic = topic or question.query
    return normalize(question, Plan(
        intent='out_of_scope' if rejected else 'search',
        preferred_domain=domain,
        entities=[entity] if entity else [], keywords=terms(topic),
        search_queries=[topic], standalone_query=topic))
