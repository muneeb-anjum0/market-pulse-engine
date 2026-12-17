import json
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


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
    semantic_query: str = Field(min_length=1, max_length=1000)


def decode_plan(raw, question):
    values, _ = json.JSONDecoder().raw_decode(raw[raw.index('['):])
    if len(values) == 1 and isinstance(values[0],list):
        values = values[0]
    category, entity, phrase = values[:3]
    category = category.strip().lower()
    if category == 'current':
        category = question.active_domain
    if isinstance(phrase, list):
        phrase = ' '.join(phrase)
    if category not in ('news', 'research', 'out_of_scope'):
        raise ValueError('Invalid planner category')
    rejected = category == 'out_of_scope'
    names = [entity] if isinstance(entity, str) else entity
    subject = ' '.join(names).strip()
    semantic = phrase.strip()
    if not semantic.casefold().startswith(subject.casefold()):
        semantic = f'{subject} {semantic}'.strip()
    return Plan(intent='out_of_scope' if rejected else 'search',
                preferred_domain=question.active_domain if rejected else category,
                entities=[name.strip() for name in names if name.strip()],
                semantic_query='out_of_scope' if rejected else semantic.replace('_', ' '))
