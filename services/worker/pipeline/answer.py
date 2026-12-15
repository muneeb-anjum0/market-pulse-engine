"""Consensus sections and a single verified article directory."""
import json
import re
from services.shared.visuals import plan_visuals
from services.shared.evidence import consensus_evidence, unique_articles, tokens, publisher
from services.worker.pipeline.grounding import resolve_passage, plain, source_name, UnknownCitation, is_refusal


def sources(rows):
    return [{'article_id':row['id'],'marker':'S'+str(index+1),'title':plain(row['title']),
             'source':source_name(row),'url':row['url'],'published_at':row.get('published_at'),'sentiment_label':row.get('sentiment_label','neutral')}
            for index,row in enumerate(unique_articles(rows))]


def grounded_prose(line,rows):
    """Drop unsupported additions against all retrieved text, not agreement hints."""
    context=' '.join(row['title']+' '+row.get('summary','') for row in rows)
    vocabulary=tokens(context)
    numbers=set(re.findall(r'\b\d+(?:[.,]\d+)*\b',context))
    kept=[]
    for sentence in re.split(r'(?<=[.!?])\s+',line):
        clean=re.sub(r'\[S\d+\]','',sentence,flags=re.I)
        words=tokens(clean)
        figures=set(re.findall(r'\b\d+(?:[.,]\d+)*\b',clean))
        if words and len(words & vocabulary)/len(words)<.45:continue
        if not figures<=numbers:continue
        if not (words & {'month','week','day','hour','year','minute','second'})<=vocabulary:continue
        kept.append(sentence)
    return ' '.join(kept)


def format_answer(text,rows):
    if not text.strip() or is_refusal(text):raise ValueError('Empty answer or refusal')
    for number in re.findall(r'\[S(\d+)\]',text,re.I):
        if not 1<=int(number)<=len(rows):raise UnknownCitation('Unavailable source')
    evidence=consensus_evidence(rows)
    sections={'overview':[],'additional':[],'depth':[]};section='overview'
    visual_types = None
    for line in text.splitlines():
        if line.lstrip().startswith('{"visuals"'):
            try:
                proposed_types = json.loads(line)['visuals']
                if isinstance(proposed_types, list):
                    visual_types = proposed_types
            except (ValueError, KeyError):
                pass
            continue
        is_heading = line.lstrip().startswith('### ')
        line=plain(line).strip(' #*-')
        if not line:continue
        if re.match(r'^overview\s*:?',line,re.I):
            section='overview';line=re.sub(r'^overview\s*:?','',line,flags=re.I).strip()
        elif re.match(r'^in.depth\s*:?$',line,re.I):
            section='depth';continue
        elif re.match(r'^(?:additional|distinct|single.source)',line,re.I):
            section='additional';continue
        elif re.match(r'^sources\s*:',line,re.I):break
        if section == 'depth' and is_heading:
            line = '### ' + line
        if line:sections[section].append(line)
    overview=[]
    for line in sections['overview']:
        if 'do not establish multi-source consensus' in line.casefold():continue
        line=grounded_prose(line,rows)
        if not line:continue
        checked=resolve_passage(line,rows,link_names=False)
        if not checked:continue
        # A universal confirmation claim cannot silently merge conflicting figures.
        ids={c['article_id'] for c in checked['citations']}
        numbers=set(re.findall(r'\b\d+(?:[.,]\d+)*\b',re.sub(r'\[S\d+\]','',line)))
        if re.search(r'\b(?:all sources|every outlet|unanimously)\b',line,re.I) and numbers:
            cited=[row for row in rows if row['id'] in ids]
            if any(not numbers<=set(re.findall(r'\b\d+(?:[.,]\d+)*\b',row['title']+' '+row.get('summary',''))) for row in cited):continue
        if not checked['citations']:
            ranked=sorted(enumerate(rows),key=lambda item:len(tokens(line)&tokens(item[1]['title']+' '+item[1].get('summary',''))),reverse=True)
            indices=[index for index,row in ranked[:min(2,len(rows))]]
            line+=' '+''.join('[S'+str(index+1)+']' for index in indices)
        overview.append(line)
    if not overview:
        # Preserve actual source facts if the model omits a usable Overview.
        pieces=[]
        for index,row in enumerate(rows[:3]):
            text=plain(row.get('summary') or row['title'])
            if text.endswith('...'):text=plain(row['title'])
            text=text.rstrip('.!?')
            pieces.append(text+' [S'+str(index+1)+'].')
        overview=[' '.join(pieces)]
    proposed=[]
    for line in sections['additional']:
        checked=resolve_passage(line,rows,link_names=False)
        if checked:proposed.extend(c['article_id'] for c in checked['citations'])
    details=[];used_words=tokens(' '.join(overview))
    for article_id in dict.fromkeys(proposed):
        index=next(i for i,row in enumerate(rows) if row['id']==article_id)
        row=rows[index];words=tokens(row['title'])
        other_words=tokens(' '.join(other['title']+' '+other.get('summary','') for other in rows
                          if publisher(other['source'])!=publisher(row['source'])))
        if len(words-other_words)<2 or len(words-used_words)<2:continue
        details.append('According to [S'+str(index+1)+'], '+row['title'].rstrip('.!?')+'.')
        used_words.update(words)
        if len(details)==3:break
    result=[]
    for name,lines in [('Overview',overview),('Additional reported details',details[:3])]:
        if not lines:continue
        paragraphs=[]
        for line in lines:
            paragraph=resolve_passage(line,rows,link_names=False)
            paragraphs.append(paragraph)
        result.append({'title':name,'paragraphs':paragraphs})
    depth=[]
    lead=None
    for line in sections['depth']:
        if line.startswith('### ') or re.match(r'^(Core Developments|Key Developments|Diverging Perspectives)', line, re.I):
            lead = line.removeprefix('### ')
            continue
        if lead in {'Key Figures, Stakeholders & Reactions', 'Broader Implications & What to Watch'}:
            continue
        grounded=grounded_prose(line,rows)
        if grounded:
            paragraph=resolve_passage(grounded,rows,link_names=False)
            if not paragraph or not paragraph['citations']:continue
            paragraph['lead']=lead or 'Reported context'
            depth.append(paragraph)
    from services.api.services.briefing import editorial_sections
    fallback_points = editorial_sections(rows)['in_depth']
    if not any(paragraph['lead'].startswith(('Core Developments', 'Key Developments')) for paragraph in depth):
        core = fallback_points[0]
        depth[:0] = [{**paragraph, 'lead': core['title']} for paragraph in core['paragraphs']]
    if len({paragraph['lead'] for paragraph in depth}) < 2:
        for point in fallback_points[1:]:
            depth.extend({**paragraph, 'lead': point['title']} for paragraph in point['paragraphs'])
    result.insert(1, {'title': 'In-Depth', 'paragraphs': depth})
    visuals = [item for item in plan_visuals(rows) if visual_types is None or item['type'] in visual_types]
    return {'visuals':visuals,'sections':result,'overview':result[0]['paragraphs'],'in_depth':depth,'sources':sources(rows),'consensus':evidence}
