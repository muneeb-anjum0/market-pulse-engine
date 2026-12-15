"""Deterministic perspective contrasts with exact supporting article references."""
from collections import Counter, defaultdict
from services.shared.feeds import get_feeds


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
            'framing_contrast':frame_contrast(articles)}
