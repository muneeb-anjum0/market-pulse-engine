"""Consensus sections and a single verified article directory."""
import json
import re
from services.shared.visuals import plan_visuals
from services.shared.evidence import consensus_evidence, unique_articles, tokens, publisher
from services.worker.pipeline.grounding import resolve_passage, plain, source_name, UnknownCitation, is_refusal, aliases, match_reference


def sources(rows):
    return [{'article_id':row['id'],'marker':'S'+str(index+1),'title':plain(row['title']),
             'source':source_name(row),'url':row['url'],'published_at':row.get('published_at'),'sentiment_label':row.get('sentiment_label','neutral')}
            for index,row in enumerate(unique_articles(rows))]


def grounded_prose(line,rows):
    """Drop unsupported additions against all retrieved text, not agreement hints."""
    context=' '.join(row['title']+' '+(row.get('excerpt') or row.get('summary', '')) for row in rows)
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


def distinct_prose(paragraph, seen):
    text = ''.join(part['text'] for part in paragraph['segments'] if part['type'] == 'text')
    text = re.sub(r'\s+([,.!?])', r'\1', text)
    sentences = []
    for sentence in re.split(r'(?<=[.!?])\s+', text.strip()):
        words = tuple(re.findall(r'\w+', sentence.casefold()))
        if not words or words in seen:
            continue
        seen.add(words)
        sentences.append(sentence)
    paragraph['prose'] = ' '.join(sentences)
    return bool(sentences)


def named_sources(text, rows):
    return {
        index for index, row in enumerate(rows, 1)
        if any(re.search(r'(?<!\w)' + re.escape(name) + r'(?!\w)', text, re.I)
               for name in aliases(row) if len(name) >= 4)
    }


def align_attributions(text, rows):
    sentences = re.split(r'(?<=[.!?])\s+', text)
    explicit = set()
    corrected = []
    for sentence in sentences:
        named = named_sources(sentence, rows)
        if named:
            explicit.update(named)
            sentence = re.sub(r'\[S\d+\]', '', sentence, flags=re.I).strip()
            sentence += ' ' + ''.join(f'[S{index}]' for index in sorted(named))
        corrected.append(sentence)
    if explicit:
        corrected = [part for part in corrected if re.sub(r'\[S\d+\]', '', part, flags=re.I).strip()]
    return ' '.join(corrected)


def thematic_heading(heading, text, rows):
    if not named_sources(heading, rows):
        return heading
    for pattern, title in (
        (r'\b(?:differ|conflicting|disputed|figures)\b', 'Conflicting Details & Accounts'),
        (r'\b(?:injured|hospital|rescue|casualties)\b', 'Casualties & Emergency Response'),
        (r'\b(?:investigation|inquiry|officials?)\b', 'Official Response & Investigation'),
    ):
        if re.search(pattern, text, re.I):
            return title
    return 'What Happened'


def format_answer(text, rows, *, require_generated=False):
    if not text.strip() or is_refusal(text):raise ValueError('Empty answer or refusal')
    text = re.sub(
        r'\[(S\d+(?:\s*[,;/]\s*S\d+)+)\]',
        lambda match: ''.join(f'[{marker}]' for marker in re.findall(r'S\d+', match[1], re.I)),
        text, flags=re.I,
    )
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
        line = re.sub(r'^\s*\d+[.)]\s+', '', line)
        is_heading = bool(re.match(r'^\s*#{2,5}\s+', line)) or bool(re.fullmatch(r'\s*\*\*[^*]+\*\*\s*', line))
        line=plain(line).strip(' #*-')
        if not line:continue
        if re.match(r'^overview\s*:?',line,re.I):
            section='overview';line=re.sub(r'^overview\s*:?','',line,flags=re.I).strip()
        elif re.match(r'^(?:in[ -]depth|detailed analysis)\b', line, re.I):
            section = 'depth'
            remainder = re.sub(r'^(?:in[ -]depth(?: analysis)?|detailed analysis)\s*:?\s*', '', line, flags=re.I).strip('* ')
            if remainder:
                sections['depth'].append('### ' + remainder)
            continue
        elif re.match(r'^(?:additional|distinct|single.source)',line,re.I):
            section='additional';continue
        elif re.match(r'^sources\s*:',line,re.I):break
        if section == 'depth' and is_heading:
            line = '### ' + line
        if line:sections[section].append(line)
    if require_generated and not sections['depth']:
        if sections['additional']:
            sections['depth'] = sections['additional']
            sections['additional'] = []
        elif len(sections['overview']) > 1:
            sections['depth'] = sections['overview'][1:]
            sections['overview'] = sections['overview'][:1]
    overview=[]
    for line in sections['overview']:
        if 'do not establish multi-source consensus' in line.casefold():continue
        line=grounded_prose(line,rows)
        if not line:continue
        if require_generated:
            line = align_attributions(line, rows)
        checked=resolve_passage(line,rows,link_names=False)
        if not checked:continue
        # A universal confirmation claim cannot silently merge conflicting figures.
        ids={c['article_id'] for c in checked['citations']}
        numbers=set(re.findall(r'\b\d+(?:[.,]\d+)*\b',re.sub(r'\[S\d+\]','',line)))
        if re.search(r'\b(?:all sources|every outlet|unanimously)\b',line,re.I) and numbers:
            cited=[row for row in rows if row['id'] in ids]
            if any(not numbers<=set(re.findall(r'\b\d+(?:[.,]\d+)*\b',row['title']+' '+(row.get('excerpt') or row.get('summary', '')))) for row in cited):continue
        if not checked['citations']:
            ranked=sorted(enumerate(rows),key=lambda item:len(tokens(line)&tokens(item[1]['title']+' '+item[1].get('summary',''))),reverse=True)
            indices=[index for index,row in ranked[:min(2,len(rows))]]
            line+=' '+''.join('[S'+str(index+1)+']' for index in indices)
        overview.append(line)
    if not overview and require_generated:
        for index, row in enumerate(rows):
            excerpt = plain(row.get('excerpt') or row.get('summary') or row['title'])
            for sentence in re.split(r'(?<=[.!?])\s+', excerpt):
                sentence = sentence.strip()
                if len(tokens(sentence)) < 6:
                    continue
                line = grounded_prose(sentence, rows)
                if line:
                    overview.append(line + f' [S{index + 1}]')
                    break
            if overview:
                break
        if not overview:
            raise ValueError("Summary omitted the Overview")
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
    depth = []
    blocks = {}
    lead = 'Reported context'
    for line in sections['depth']:
        if line.startswith('### ') or re.match(r'^(Core Developments|Key Developments|Diverging Perspectives)', line, re.I):
            heading, separator, remainder = line.removeprefix('### ').partition(': ')
            lead = heading.strip('* ')
            if not separator:
                continue
            line = remainder
        else:
            inline_heading = re.match(r'^(.{3,70}?):\*?\*?\s+(.+)$', line)
            if inline_heading and ':' not in inline_heading[1]:
                lead, line = inline_heading.groups()
        if lead not in {'Key Figures, Stakeholders & Reactions', 'Broader Implications & What to Watch'}:
            blocks.setdefault(lead, []).append(line)
    for lead, lines in blocks.items():
        raw = ' '.join(lines)
        grounded = grounded_prose(raw, rows)
        if require_generated and grounded and not re.search(r'\[S\d+\]', grounded, re.I):
            original_markers = re.findall(r'\[S\d+\]', raw, re.I)
            grounded += ' ' + ''.join(dict.fromkeys(original_markers))
        if require_generated and grounded:
            grounded = align_attributions(grounded, rows)
        paragraph = resolve_passage(grounded, rows, link_names=False) if grounded else None
        if require_generated and paragraph and not paragraph['citations']:
            words = tokens(grounded)
            supported = [
                (index, len(words & tokens(row['title'] + ' ' + (row.get('excerpt') or row.get('summary', '')))))
                for index, row in enumerate(rows)
            ]
            supported.sort(key=lambda pair: pair[1], reverse=True)
            markers = ''.join(f'[S{index + 1}]' for index, overlap in supported[:2]
                              if overlap >= max(3, len(words) * 0.45))
            if markers:
                paragraph = resolve_passage(grounded + ' ' + markers, rows, link_names=False)
        if paragraph and paragraph['citations']:
            paragraph['lead'] = thematic_heading(lead, raw, rows)
            depth.append(paragraph)
    seen = set()
    used_leads = set()
    for paragraph in result[0]['paragraphs']:
        distinct_prose(paragraph, seen)
    unique_depth = []
    for paragraph in depth:
        if paragraph['lead'] not in used_leads and distinct_prose(paragraph, seen):
            unique_depth.append(paragraph)
            used_leads.add(paragraph['lead'])
    depth = unique_depth[:4]
    if require_generated and not depth:
        for index, row in enumerate(rows):
            excerpt = plain(row.get('excerpt') or row.get('summary') or '')
            for sentence in re.split(r'(?<=[.!?])\s+', excerpt):
                sentence = sentence.strip()
                if len(tokens(sentence)) < 6:
                    continue
                grounded = grounded_prose(sentence, rows)
                if not grounded:
                    continue
                paragraph = resolve_passage(grounded + f' [S{index + 1}]', rows, link_names=False)
                if paragraph and paragraph['citations'] and distinct_prose(paragraph, seen):
                    paragraph['lead'] = 'Key Findings'
                    depth.append(paragraph)
                    break
            if depth:
                break
    if require_generated and (not depth or not any(p['prose'] for p in result[0]['paragraphs'])):
        raise ValueError(f"Summary omitted distinct analysis ({len(sections['depth'])} lines, {len(blocks)} topic blocks)")
    result.insert(1, {'title': 'In-Depth', 'paragraphs': depth})
    if require_generated:
        paragraphs = result[0]['paragraphs']
        result[0]['paragraphs'] = [{
            'prose': ' '.join(p['prose'] for p in paragraphs if p['prose']),
            'citations': list({c['article_id']: c for p in paragraphs for c in p['citations']}.values()),
        }]
    visuals = [item for item in plan_visuals(rows) if visual_types is None or item['type'] in visual_types]
    return {'visuals':visuals,'sections':result,'overview':result[0]['paragraphs'],'in_depth':depth,'sources':sources(rows),'consensus':evidence}



def clean_model_prose(value):
    """Discard structural fragments even when the outer object is valid."""
    value = re.sub(r'```[^\n]*', '', value)
    value = re.sub(r'\[S(\d+)\]', r' SOURCEID\1TOKEN ', value, flags=re.I)
    value = re.sub(r'[\[{].*', '', value, flags=re.S)
    value = re.sub(r'"[^"\n]+"\s*:\s*.*', '', value, flags=re.S)
    value = re.sub(r'[{}\[\]\x60]', '', value)
    value = re.sub(r'SOURCEID(\d+)TOKEN', r'[S\1]', value)
    return plain(value).strip()


def format_generated_json(text, rows):
    from services.worker.pipeline.schema import normalize_output
    data = normalize_output(text)
    lines = ['Overview', clean_model_prose(data['overview']), 'In-Depth']
    for point in data['in_depth'][:4]:
        if (not isinstance(point, dict) or set(point) != {'heading', 'body', 'sources'}
                or not isinstance(point['heading'], str) or not isinstance(point['body'], str)
                or not isinstance(point['sources'], list)):
            raise ValueError('Model returned an invalid analysis point')
        markers = []
        for value in point['sources']:
            if not isinstance(value, str):
                raise ValueError('Invalid citation value')
            marker = re.fullmatch(r'\[?(S[1-9]\d*)\]?', value, re.I)
            if marker:
                markers.append(f'[{marker[1].upper()}]')
                continue
            matches = [index + 1 for index in match_reference(value, rows)]
            if value in {row['url'] for row in rows}:
                matches = [index + 1 for index, row in enumerate(rows) if value == row['url']]
            if not matches:
                raise UnknownCitation('Unknown cited outlet')
            markers.extend(f'[S{index}]' for index in matches[:1])
        heading = clean_model_prose(point['heading'])
        body = clean_model_prose(point['body'])
        if heading and body:
            existing = set(re.findall(r'\[S\d+\]', body, re.I))
            markers = [marker for marker in dict.fromkeys(markers) if marker not in existing]
            lines.extend(['### ' + heading, body + (' ' + ''.join(markers) if markers else '')])
    return format_answer('\n'.join(lines), rows, require_generated=True)
