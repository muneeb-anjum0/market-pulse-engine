"""Deterministic perspective contrasts with exact supporting article references."""
from services.shared.visuals import plan_visuals
from collections import Counter, defaultdict
from services.shared.feeds import get_feeds
from services.worker.pipeline.grounding import resolve_passage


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
    articles = [dict(row, source_name=row.get('source_name') or names.get(row['source'], row['source'])) for row in articles]
    overview = [resolve_passage(' '.join(row['title'].rstrip('.!?') + ' [S' + str(index + 1) + '].' for index, row in enumerate(articles[:3])), articles, link_names=False)]
    context=[]
    for index,row in enumerate(articles):
        detail=row.get('summary') or row['title']
        if detail.strip().rstrip('.!?') == row['title'].strip().rstrip('.!?'):
            continue
        context.append(resolve_passage(detail + ' [S' + str(index + 1) + ']',articles,link_names=False))

    framing=[]
    for label in ('positive','neutral','negative'):
        matches=[(i,row) for i,row in enumerate(articles) if row['sentiment_label']==label]
        if not matches:continue
        index,row=matches[0]
        text=(names.get(row['source'],row['source']) + ' covers ' + row['title'].rstrip('.!?') +
              '. Its excerpt is classified as ' + label + ' by the local sentiment model [S' + str(index+1) + '].')
        framing.append(resolve_passage(text,articles,link_names=False))
    limits=resolve_passage('The retrieved excerpts establish the reported developments above, but do not independently verify the reporting or establish downstream outcomes. Read the original coverage before treating a projected impact as confirmed. '+''.join('[S'+str(i+1)+']' for i in range(min(2,len(articles)))),articles,link_names=False)
    stakeholders = []
    for index, row in enumerate(articles):
        names = ', '.join(entity['text'] for entity in row.get('entities', [])[:4] if entity.get('text'))
        if names:
            stakeholders.append(resolve_passage('Named in the retrieved excerpt: ' + names + ' [S' + str(index+1) + '].', articles, link_names=False))
    points=[{'title':'Core Developments & Timeline','paragraphs':context or overview},
            {'title':'Coverage & Framing','paragraphs':framing},
            {'title':'Key Figures, Stakeholders & Reactions','paragraphs':stakeholders or [limits]},
            {'title':'Broader Implications & What to Watch','paragraphs':[limits]}]
    return {'overview':overview,'in_depth':points}
