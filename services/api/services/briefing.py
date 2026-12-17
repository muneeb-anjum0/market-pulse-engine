import re
"""Deterministic perspective contrasts with exact supporting article references."""
from services.shared.visuals import plan_visuals
from collections import Counter, defaultdict
from services.shared.feeds import get_feeds
from services.worker.pipeline.grounding import plain, resolve_passage


def frame_contrast(articles):
    groups = defaultdict(list)
    for article in articles:
        groups[article['sentiment_label']].append(article)
    if not groups['negative'] or not (groups['positive'] or groups['neutral']):
        return None
    names = {feed['id']:feed['name'] for feed in get_feeds()}
    negative = sorted({names.get(row['source'],row['source']) for row in groups['negative']})
    other = sorted({names.get(row['source'],row['source']) for row in groups['positive']+groups['neutral']})
    if not any(a['source'] != b['source'] for a in groups['negative'] for b in groups['positive']+groups['neutral']):
        return None
    outlets=[]
    for source in sorted({row['source'] for row in articles}):
        counts=Counter(row['sentiment_label'] for row in articles if row['source']==source)
        outlets.append({'source':source,'name':names.get(source,source),
                        'counts':{label:counts[label] for label in ('positive','neutral','negative')}})
    counts=Counter(row['sentiment_label'] for row in articles)
    ring=[{'label':label,'count':counts[label],'percentage':100*counts[label]/len(articles)}
          for label in ('positive','neutral','negative')]
    return {'title':'Media Framing Contrast','ring':ring,'outlets':outlets,
            'basis':'Retrieved articles, not editorial bias','total':len(articles),
            'dominant_percent':round(max(counts.values())*100/len(articles)),
            'text':'Negative tone appears in reports from '+', '.join(negative)+'. Neutral or positive tone appears in reports from '+', '.join(other)+
                   ' in this result set. This compares model-assigned tone, not factual accuracy or proof that every result describes the same event.',
            'article_ids':[row['id'] for row in articles]}


def instant_brief(articles):
    counts = Counter(row['sentiment_label'] for row in articles)
    return {'sentiments':{label:counts[label] for label in ('positive','neutral','negative')},
            'source_count':len({row['source'] for row in articles}),
            'framing_contrast':frame_contrast(articles), 'visuals':plan_visuals(articles), **editorial_sections(articles)}


def editorial_sections(articles):
    if not articles:
        return {'overview': [], 'in_depth': []}
    names = {feed['id']: feed['name'] for feed in get_feeds()}
    research = articles[0].get('domain') == 'research'
    articles = [dict(row, source_name=(
        row.get('source_name') or
        (f"{row['journal']} ({row['publication_year']})" if research and row.get('journal') and row.get('publication_year') else None) or
        (row.get('journal') if research else None) or names.get(row['source'], row['source']))) for row in articles]

    def without_embedded_source(detail, row):
        labels = {row.get('source_name'), row.get('journal'), row.get('source')}
        if row.get('journal'):
            detail = re.sub(r'\s*' + re.escape(row['journal']) + r'(?:\s*\([^)]*\))*[.!?]*\s*$',
                            '', detail, flags=re.I)
        if row.get('journal') and row.get('publication_year'):
            labels.add(f"{row['journal']} ({row['publication_year']})")
        for label in sorted((label for label in labels if label), key=len, reverse=True):
            detail = re.sub(r'\s*(?:[,;|]\s*)?' + re.escape(label) + r'\s*[.!?]*\s*$', '', detail, flags=re.I)
        return detail.strip().rstrip('.!?')

    reported = []
    seen = set()
    for index, row in enumerate(articles):
        detail = without_embedded_source((row.get('summary') or row['title']).strip(), row)
        if not detail:
            detail = row['title'].strip().rstrip('.!?')
        if detail.casefold() in seen:
            continue
        seen.add(detail.casefold())
        reported.append((index, detail))

    def cite_reports(reports):
        # Only our generated IDs are citation syntax. Feed text can contain footnotes.
        markers = ', '.join(f'[S{index + 1}]' for index, _ in reports)
        links = resolve_passage(markers, articles, link_names=False)
        prose = plain(' '.join(detail + '.' for _, detail in reports))
        prose = re.sub(r'\s*\[S?\d+\]', '', prose, flags=re.I)
        if not links:
            return dict(prose=prose, claim=prose, citations=[], markdown=prose,
                        segments=[{'type': 'text', 'text': prose}])
        return dict(prose=prose, citations=links['citations'],
                    claim=prose + ' ' + links['claim'], markdown=prose + ' ' + links['markdown'],
                    segments=[{'type': 'text', 'text': prose + ' '}, *links['segments']])

    overview = [cite_reports([(i, without_embedded_source(articles[i]['title'], articles[i]) or detail)
                              for i, detail in reported[:4]])]
    chronological = sorted(reported, key=lambda item: articles[item[0]].get('published_at') or '9999')
    points = []
    title_only = {articles[index]['title'].strip().rstrip('.!?').casefold() for index, _ in reported[:4]}
    remaining = [(index, detail) for index, detail in chronological if detail.casefold() not in title_only]
    if research:
        points = []
        findings, study_details = remaining[:2], remaining[2:4]
        if findings:
            points.append({'title': 'Key Findings', 'paragraphs': [cite_reports(findings)]})
        if study_details:
            points.append({'title': 'Study Details', 'paragraphs': [cite_reports(study_details)]})
        return {'overview': overview, 'in_depth': points}

    topics = (
        ('Official Statements & Investigation', r'\b(?:police|investigation|inquiry|officials?|arrested|statement)\b'),
        ('Casualties & Emergency Response', r'\b(?:killed|injured|casualties|hospital|rescue|evacuated|wounded)\b'),
        ('Market & Policy Impact', r'\b(?:market|prices?|rates?|tariffs?|policy|shares|investment)\b'),
        ('Legal & Institutional Response', r'\b(?:court|charges?|hearing|lawsuit|committee|tribunal)\b'),
    )
    for title, pattern in topics:
        matches = [(index, detail) for index, detail in remaining if re.search(pattern, detail, re.I)]
        if matches and len(matches) < len(remaining):
            points.append({'title': title, 'paragraphs': [cite_reports(matches)]})
            consumed = {index for index, _ in matches}
            remaining = [(index, detail) for index, detail in remaining if index not in consumed]
        if len(points) == 3:
            break
    core = [cite_reports(remaining)] if remaining else []
    if core:
        points.insert(0, {'title': 'What Happened', 'paragraphs': core})
    return {'overview': overview, 'in_depth': [point for point in points if point['paragraphs']]}
