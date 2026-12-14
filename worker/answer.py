"""Consensus sections and a single verified article directory."""
import re
from shared.evidence import consensus_evidence, unique_articles, tokens, publisher
from worker.grounding import resolve_passage, plain, source_name, UnknownCitation, is_refusal


def sources(rows):
    return [{'article_id':row['id'],'marker':'S'+str(index+1),'title':plain(row['title']),
             'source':source_name(row),'url':row['url'],'sentiment_label':row.get('sentiment_label','neutral')}
            for index,row in enumerate(unique_articles(rows))]


def format_answer(text,rows):
    if not text.strip() or is_refusal(text):raise ValueError('Empty answer or refusal')
    for number in re.findall(r'\[S(\d+)\]',text,re.I):
        if not 1<=int(number)<=len(rows):raise UnknownCitation('Unavailable source')
    evidence=consensus_evidence(rows)
    sections={'overview':[],'additional':[]};section='overview'
    for line in text.splitlines():
        line=plain(line).strip(' #*-')
        if not line:continue
        if re.match(r'^overview\s*:?',line,re.I):
            section='overview';line=re.sub(r'^overview\s*:?','',line,flags=re.I).strip()
        elif re.match(r'^(?:additional|distinct|single.source)',line,re.I):
            section='additional';continue
        elif re.match(r'^sources\s*:',line,re.I):break
        if line:sections[section].append(line)
    overview=[]
    for line in sections['overview']:
        ids={int(n)-1 for n in re.findall(r'\[S(\d+)\]',line,re.I)}
        words=tokens(re.sub(r'\[S\d+\]','',line))
        numbers=set(re.findall(r'\b\d+(?:[.,]\d+)*\b',re.sub(r'\[S\d+\]','',line)))
        supports=[claim for claim in evidence if words and len(words & tokens(claim['text']))/len(words)>=.65
                  and numbers<=set(re.findall(r'\b\d+(?:[.,]\d+)*\b',claim['text']))
                  and len({publisher(rows[int(sid[1:])-1]['source']) for sid in set(claim['source_ids']) & {'S'+str(i+1) for i in ids}})>=2]
        if len({publisher(rows[i]['source']) for i in ids})>=2 and supports:overview.append(line)
    if not overview:
        overview=[claim['text']+' '+''.join('['+sid+']' for sid in claim['source_ids']) for claim in evidence[:3]]
    if not overview:
        overview=['The retrieved excerpts do not establish multi-source consensus on the core facts. The details below remain attributed reporting.']
    # Model-proposed detail citations select evidence, never rewrite its numbers or roles.
    proposed=[]
    for line in sections['additional']:
        checked=resolve_passage(line,rows,link_names=False)
        if checked:proposed.extend(c['article_id'] for c in checked['citations'])
    order=list(dict.fromkeys([rows[0]['id'],*proposed,*[row['id'] for row in rows]]))
    details=[];used_words=tokens(' '.join(overview))
    for article_id in order:
        index=next(i for i,row in enumerate(rows) if row['id']==article_id)
        row=rows[index];words=tokens(row['title'])
        if len(words-used_words)<2:continue
        # An extractive title keeps a casualty count attached to its actual predicate.
        details.append('According to [S'+str(index+1)+'], '+row['title'].rstrip('.!?')+'.')
        used_words.update(words)
        if len(details)==3:break
    result=[]
    for name,lines in [('Overview',overview),('Additional reported details',details[:3])]:
        if not lines:continue
        paragraphs=[]
        for line in lines:
            paragraph=resolve_passage(line,rows,link_names=False)
            paragraph['markdown']=''.join(segment['text'] if segment['type']=='text' else '['+segment['marker']+']' for segment in paragraph['segments'])
            paragraph['claim']=paragraph['markdown']
            paragraphs.append(paragraph)
        result.append({'title':name,'paragraphs':paragraphs})
    return {'sections':result,'sources':sources(rows),'consensus':evidence}
