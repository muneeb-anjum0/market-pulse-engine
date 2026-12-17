"""Resolve model citations to retrieved URLs without judging paraphrase overlap."""
import re
from difflib import SequenceMatcher
from urllib.parse import urlsplit


class UnknownCitation(ValueError):
    pass


def plain(value):
    return ' '.join(str(value).replace(chr(0x2014), ', ').replace(chr(0x2013), ' to ').split())


def source_name(article):
    label = article.get('source_name') or article.get('source')
    if not label or label == article.get('title'):
        label = urlsplit(article.get('url', '')).hostname or 'Unknown publisher'
    return plain(label).rstrip('.')


def aliases(article):
    values={source_name(article),*(article.get('aliases') or [])}
    if article.get('journal'):
        values.add(article['journal'])
        if article.get('publication_year'):
            values.add(f"{article['journal']} ({article['publication_year']})")
    return {plain(value) for value in values if len(plain(value))>=3}


def reference_key(value):
    value = re.sub(r'\s*\([^)]*\)', ' ', plain(value))
    return ' '.join(re.findall(r'[a-z0-9]+', value.casefold()))


def match_reference(label, articles):
    normalized=plain(label).casefold()
    exact=[index for index,article in enumerate(articles)
           if normalized in {value.casefold() for value in aliases(article)}]
    if exact:return exact[:1]
    key = reference_key(label)
    if key:
        partial = {i for i, row in enumerate(articles) for alias in aliases(row)
                   if len(key) >= 4 and (reference_key(alias).startswith(key + ' ')
                   or key.removesuffix(' news') == reference_key(alias))}
        if len(partial) == 1:
            return list(partial)
        normalized_aliases = [
            (index, reference_key(alias))
            for index, article in enumerate(articles) for alias in aliases(article)
        ]
        exact = [index for index, alias in normalized_aliases if alias == key]
        if exact:
            return list(dict.fromkeys(exact))[:1]
        matches = [(SequenceMatcher(None, key, alias).ratio(), index)
                   for index, alias in normalized_aliases if len(alias) >= 8]
        if matches:
            best = max(score for score, _ in matches)
            winners = list(dict.fromkeys(index for score, index in matches if score >= max(.82, best - .02)))
            if best >= .82 and len(winners) == 1:
                return winners
    scores=[SequenceMatcher(None,normalized,plain(article['title']).casefold()).ratio() for article in articles]
    if scores and max(scores)>=.58:return [scores.index(max(scores))]
    return []


def resolve_passage(text, articles, link_names=True):
    text=plain(text).strip(' -*•').replace('**','').replace('`','')
    if not text:return None
    for value in re.findall(r'\[\s*(?:S\s*)?(\d+)\s*\]',text,re.I):
        if not 1<=int(value)<=len(articles):raise UnknownCitation('Unknown retrieved citation S'+value)
    slots=[]
    def slot(indices):
        # Every generated URL is replaced by a database URL, never trusted.
        if not indices:return ''
        marker='\x00'+str(len(slots))+'\x00';slots.append(indices);return marker
    def markdown(match):
        label,url=match.groups()
        indices=[i for i,article in enumerate(articles) if article['url']==url]
        if not indices:indices=match_reference(label,articles)
        return slot(indices) if indices else label
    text=re.sub(r'\[([^\]]+)\]\(([^)]*)\)',markdown,text)
    def bracket(match):
        label=match.group(1)
        numeric=re.fullmatch(r'\s*(?:S\s*)?(\d+)\s*',label,re.I)
        indices=[int(numeric.group(1))-1] if numeric else match_reference(label,articles)
        return slot(indices) if indices else label
    text=re.sub(r'\[([^\]]+)\]',bracket,text)
    text=re.sub(r'\(([^()]{3,100})\)',lambda match:slot(match_reference(match.group(1),articles)) or match.group(0),text)
    # Preserve already resolved slots while linking plain outlet mentions.
    names=sorted({name for article in articles for name in aliases(article)},key=len,reverse=True)
    if names and link_names:
        pattern=r'(?<!\w)('+ '|'.join(re.escape(name) for name in names)+r')(?!\w)'
        text=re.sub(pattern,lambda match:slot(match_reference(match.group(1),articles)),text,flags=re.I)
    # Model-written naked URLs are not exposed as invented clickable references.
    text=re.sub(r'https?://[^\s\x00]+','',text)
    parts=re.split(r'\x00(\d+)\x00',text)
    segments=[];citations=[];seen=set();markdown_parts=[]
    for index,part in enumerate(parts):
        if index%2==0:
            if part:segments.append({'type':'text','text':part});markdown_parts.append(part)
            continue
        for article_index in slots[int(part)]:
            article=articles[article_index]
            if urlsplit(article['url']).scheme not in {'http','https'}:continue
            citation={'marker':'S'+str(article_index+1),'article_id':article['id'],'source':source_name(article),'title':plain(article['title']),'url':article['url'],
                      'sentiment_label':article.get('sentiment_label','neutral')}
            # Replace an adjacent plain outlet mention with its link, not a repeated caption.
            if segments and segments[-1]['type']=='text':
                previous=segments[-1]['text']
                for name in sorted(aliases(article),key=len,reverse=True):
                    updated=re.sub(r'(?<!\w)'+re.escape(name)+r'\s*$','',previous,flags=re.I)
                    if updated!=previous:
                        segments[-1]['text']=updated
                        markdown_parts[-1]=updated
                        break
            if segments and segments[-1]['type']=='citation' and segments[-1]['article_id']==article['id']:
                continue
            segments.append({'type':'citation',**citation})
            label=source_name(article).replace('[','').replace(']','')
            url=article['url'].replace('(','%28').replace(')','%29')
            markdown_parts.append('['+label+']('+url+')')
            if article['id'] not in seen:citations.append(citation);seen.add(article['id'])
    claim=plain(''.join(segment.get('text',segment.get('source','')) for segment in segments))
    if not claim:return None
    return {'claim':claim,'segments':segments,'citations':citations,'markdown':''.join(markdown_parts)}


def is_refusal(text):
    return bool(re.match(r"^(?:sorry\b|i (?:cannot|can't|am unable to) (?:answer|provide|help))",plain(text),re.I))


def validate_line(line, articles):
    """Compatibility entry point for source resolution, not fact verification."""
    try:return resolve_passage(line,articles)
    except UnknownCitation:return None
