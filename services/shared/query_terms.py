import re

FILLER = set('a an the and or not how do does did when what where why is are can to of about news latest update updates compare show studies study research say with on vs versus than better tell me behind recent reported happened'.split())

RESEARCH_TERMS = {
    'grow': ('hypertrophy', 'muscle growth'),
    'tricep': ('triceps', 'triceps brachii'),
    'chest': ('chest', 'pectoralis major'),
    'back': ('back', 'latissimus dorsi'),
    'pushdown': ('pushdown', 'extension'),
}
ALIASES = {
    'growth': 'grow', 'grows': 'grow', 'growing': 'grow', 'hypertrophy': 'grow',
    'triceps': 'tricep', 'pushdowns': 'pushdown',
}


def terms(text):
    return list(dict.fromkeys(word for word in re.findall(r'[^\W_]+', text.casefold())
                              if len(word) > 1 and word not in FILLER))[:20]


def research_groups(text):
    words = terms(text)
    if 'muscle' in words and any(ALIASES.get(word, word) == 'grow' for word in words):
        words.remove('muscle')
    return list(dict.fromkeys(RESEARCH_TERMS.get(ALIASES.get(word, word), (word,)) for word in words))


def lexical_query(groups):
    return ' OR '.join(dict.fromkeys(
        f'"{term}"' if ' ' in term else term for group in groups for term in group
    ))


def provider_queries(text):
    groups = research_groups(text)
    europe = ' AND '.join('(' + ' OR '.join(f'"{term}"' for term in group) + ')' for group in groups)
    alex = ' '.join(dict.fromkeys(group[-1] if group == RESEARCH_TERMS['tricep'] else group[0] for group in groups))
    return europe or text, alex or text


def research_context(text, groups):
    expanded = [group[0] for group in groups if group in RESEARCH_TERMS.values()]
    return text + (' Related research terms: ' + ', '.join(expanded) if expanded else '')
