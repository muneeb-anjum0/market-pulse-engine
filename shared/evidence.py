"""Conservative relevance and excerpt agreement for local briefings."""
import math
import re
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

STOP=set('a an the in on at of to for and or by with from as is are was were be been it its this that who what when where why how do does did have has latest news reporting reports report coverage covering across outlets sources compare explain happened today about'.split())

def tokens(text):
    words=re.findall(r'[a-z0-9]+',text.casefold())
    return {word.replace('northwestern','northwest').replace('southwestern','southwest').rstrip('s') if len(word)>4 else word for word in words if word not in STOP and len(word)>2}

def publisher(source):
    return {'dawn_sport':'dawn','bbc_sport':'bbc_world'}.get(source,source)

def canonical_url(url):
    parts=urlsplit(url)
    query=[(k,v) for k,v in parse_qsl(parts.query,keep_blank_values=True)
           if not k.startswith('utm_') and k not in {'fbclid','gclid'}]
    return urlunsplit((parts.scheme.lower(),parts.netloc.lower(),parts.path.rstrip('/'),urlencode(query),''))

def unique_articles(rows):
    result=[];seen_ids=set();seen_urls=set()
    for row in rows:
        url=canonical_url(row['url'])
        if row['id'] in seen_ids or url in seen_urls:continue
        seen_ids.add(row['id']);seen_urls.add(url);result.append(row)
    return result

def filter_relevant(question,rows):
    rows=unique_articles(rows)
    if not rows:return [],{'excluded_count':0,'reason':'No retrieved articles'}
    terms=tokens(question)
    top=max(float(row.get('rerank_score',0)) for row in rows)
    floor=max(-2.5,top-3.0)
    required=min(3,max(1,math.ceil(len(terms)*.6)))
    anchor=tokens(rows[0]['title'])-terms
    kept=[]
    for row in rows:
        words=tokens(row['title']+' '+row.get('summary',''))
        overlap=len(words & terms)
        score=float(row.get('rerank_score',0))
        if score<floor:continue
        # Event-specific questions need multiple anchors, not a country alone.
        if terms and overlap<required:continue
        if len(terms)>=3 and anchor and overlap<min(len(terms),3) and not words & anchor:continue
        kept.append(row)
    return kept,{'excluded_count':len(rows)-len(kept),'score_floor':round(floor,3),
                 'reason':'Relative rerank floor and query/event anchors'}

def locations(row,text):
    return {entity['text'].casefold() for entity in row.get('entities',[])
            if entity.get('label')=='LOC' and entity['text'].casefold() in text.casefold()}


def passages(row):
    items=[row['title'],*re.split(r'(?<=[.!?])\s+|[;:]\s*',row.get('summary',''))]
    items.extend(re.split(r'[;:]\s*',row['title']))
    for text in list(items):
        prefix=re.split(r'\b(?:kills?|killed|leaves?|left)\s+(?:at least\s+)?\d',text,flags=re.I)[0].strip()
        if prefix!=text:items.append(prefix)
    return list(dict.fromkeys(items))


def consensus_evidence(rows):
    """Find matching excerpt claims across distinct publishers, not outlet counts alone."""
    claims=[]
    for index,row in enumerate(rows):
        for text in passages(row):
            words=tokens(text)
            if len(words)<3:continue
            numbers=set(re.findall(r'\b\d+(?:[.,]\d+)*\b',text))
            supporters=[index]
            for other_index,other in enumerate(rows):
                if publisher(other['source'])==publisher(row['source']):continue
                # Compare sentences separately so unrelated facts cannot jointly support a claim.
                for passage in passages(other):
                    peer=tokens(passage)
                    peer_numbers=set(re.findall(r'\b\d+(?:[.,]\d+)*\b',passage))
                    if (len(words & peer)/len(words)>=.75 and (not numbers or numbers==peer_numbers)
                            and all(re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)',passage,re.I) for name in locations(row,text))):
                        supporters.append(other_index);break
            if len({publisher(rows[i]['source']) for i in supporters})<2:continue
            if any(len(words & tokens(c['text']))/max(1,len(words | tokens(c['text'])))>.65 for c in claims):continue
            claims.append({'text':text,'source_ids':['S'+str(i+1) for i in supporters],
                           'publisher_count':len({publisher(rows[i]['source']) for i in supporters})})
    # Disagreeing numeric versions cannot both become a confirmed overview.
    safe=[]
    for claim in claims:
        numbers=set(re.findall(r'\b\d+(?:[.,]\d+)*\b',claim['text']))
        words=tokens(claim['text'])
        conflict=any(numbers and (other_numbers:=set(re.findall(r'\b\d+(?:[.,]\d+)*\b',other_text)))
            and not numbers & other_numbers and len(words & tokens(other_text))/max(1,len(words | tokens(other_text)))>=.5
            for row in rows for other_text in passages(row))
        if not conflict:safe.append(claim)
    return safe[:6]
