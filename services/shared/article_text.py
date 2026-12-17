import re
from urllib.parse import urlsplit

_METADATA = re.compile(r'(?:Article|Comments) URL:\s*https?://\S+|(?:Points|#\s*Comments):\s*\d+', re.I)
_TAIL = re.compile(r'(?:\s*https?://\S+)+\s*$', re.I)


def clean_body(text):
    value = _METADATA.sub(' ', text or '')
    value = _TAIL.sub('', value)
    return re.sub(r'\.{2,}$', '.', ' '.join(value.split()))


def publisher(row, names):
    label = names.get(row['source'])
    if not label or label.casefold() == row['title'].casefold():
        label = urlsplit(row['url']).hostname or 'Unknown publisher'
    return label.removeprefix('www.').rstrip('.')
