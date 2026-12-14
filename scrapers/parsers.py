import hashlib
import calendar
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit
import feedparser
from bs4 import BeautifulSoup

def clean_html(value):
    soup = BeautifulSoup(value or '', 'html.parser')
    for el in soup(['script','style','nav','footer']): el.decompose()
    return ' '.join(soup.get_text(' ',strip=True).split())

def normalize_url(url):
    p=urlsplit(url)
    if p.scheme not in ('http','https') or not p.netloc: raise ValueError('Invalid article URL')
    return urlunsplit((p.scheme,p.netloc.lower(),p.path,p.query,''))

def parse(source, content, reddit=False):
    import json
    entries = [x['data'] for x in json.loads(content)['data']['children']] if reddit else feedparser.parse(content).entries
    result=[]
    for e in entries:
        try:
            url=normalize_url(e.get('url') if reddit else e.get('link',''))
            stamp=e.get('published_parsed') or e.get('updated_parsed')
            date=datetime.fromtimestamp(e['created_utc'],timezone.utc) if reddit else datetime.fromtimestamp(calendar.timegm(stamp),timezone.utc) if stamp else None
            result.append(dict(source=source,external_id=hashlib.sha256(url.encode()).hexdigest(),url=url,title=clean_html(e.get('title','')),body=clean_html(e.get('selftext','') if reddit else e.get('summary') or next((item.get('value','') for item in e.get('content',[])), ''))[:30000],author=(e.get('author') or '')[:128],published_at=date))
        except (ValueError,KeyError,TypeError,OverflowError): continue
    return result
